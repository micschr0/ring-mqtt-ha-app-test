import assert from 'node:assert/strict'
import { once } from 'node:events'
import { createServer } from 'node:https'
import { test } from 'node:test'
import { inspect } from 'node:util'
import { Agent, buildConnector, Dispatcher1Wrapper } from 'undici'
import { RingRestClient } from './lib/ring-client/rest-client.js'
import { useLogger } from './lib/ring-client/util.js'

// Public test fixture; the matching certificate is trusted only by the loopback test dispatcher.
const testKey = `-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgG7hRV9bU7c6n3hop
XpJkqJypEoLzJ9PPKuPXPcY4WP+hRANCAAS0mgIyFtAVcLnu5U5WWNNR5ad1Vyi3
vgmrU+5JbWwuLx043Olt7cLKHc37oeJ6FIYPNtDqx6PLZRmQjCU2Gx8N
-----END PRIVATE KEY-----`
const testCert = `-----BEGIN CERTIFICATE-----
MIIBcTCCARegAwIBAgIBATAKBggqhkjOPQQDAjAjMSEwHwYDVQQDDBhPQXV0aCBs
b29wYmFjayB0ZXN0IG9ubHkwHhcNMjAwMTAxMDAwMDAwWhcNNDAwMTAxMDAwMDAw
WjAjMSEwHwYDVQQDDBhPQXV0aCBsb29wYmFjayB0ZXN0IG9ubHkwWTATBgcqhkjO
PQIBBggqhkjOPQMBBwNCAAS0mgIyFtAVcLnu5U5WWNNR5ad1Vyi3vgmrU+5JbWwu
Lx043Olt7cLKHc37oeJ6FIYPNtDqx6PLZRmQjCU2Gx8NozwwOjAZBgNVHREEEjAQ
gg5vYXV0aC5yaW5nLmNvbTAdBgNVHQ4EFgQUayPCNVpLNWFrcm1dYL0uh2lL0YIw
CgYIKoZIzj0EAwIDSAAwRQIgSCXD3uhfkwf/kCqtEZNkuXpi+XlI80SgeXS2deRj
YdECIQC9nSTbFTuUe+sqn/r+2jRvOzOnUBcOWHljUkwAs1kkFg==
-----END CERTIFICATE-----`

async function oauthOverHttps(t, respond) {
    const origin = 'https://oauth.ring.com'
    const requests = []
    let callback
    const server = createServer({ key: testKey, cert: testCert }, async (request, response) => {
        const url = new URL(request.url, origin)
        const chunks = []
        for await (const chunk of request) chunks.push(chunk)
        const received = {
            path: url.pathname, method: request.method, cookie: request.headers.cookie,
            body: Buffer.concat(chunks).toString()
        }
        requests.push(received)
        if (url.pathname === '/oauth/v2/authorize' && url.searchParams.has('state')) {
            callback = new URL('https://ring.com/signin/callback')
            callback.search = new URLSearchParams({ state: url.searchParams.get('state'), code: 'synthetic-code' })
            if (respond.cookies) response.setHeader('Set-Cookie', respond.cookies)
            response.end(respond.page ?? '<input name="csrf-token" value="synthetic-csrf">')
            return
        }
        if (url.pathname === '/oauth/token') {
            response.setHeader('content-type', 'application/json')
            response.end(JSON.stringify({ access_token: 'synthetic-access', refresh_token: 'synthetic-refresh' }))
            return
        }
        respond[received.path]?.(response, callback)
        if (!response.writableEnded) response.writeHead(404).end()
    })
    server.listen(0, '127.0.0.1')
    await once(server, 'listening')
    const connect = buildConnector({ ca: testCert })
    const dispatcher = new Agent({
        connect(options, callback) {
            connect({ ...options, hostname: '127.0.0.1', port: server.address().port }, callback)
        }
    })
    const fetchDispatcher = new Dispatcher1Wrapper(dispatcher)
    const fetch = globalThis.fetch
    const destinations = []
    t.mock.method(globalThis, 'fetch', (input, options) => {
        destinations.push(new URL(input).origin)
        assert.equal(destinations.at(-1), origin, 'test must only contact the loopback OAuth server')
        return fetch(input, { ...options, dispatcher: fetchDispatcher, signal: AbortSignal.timeout(2000) })
    })
    const client = new RingRestClient({ email: 'account@example.invalid', password: 'synthetic-password' })
    t.after(async () => {
        client.clearTimeouts()
        await dispatcher.destroy()
        await new Promise(resolve => server.close(resolve))
    })
    return { client, requests, destinations }
}

test('2FA follows a same-origin 303 by GET without resending the code', async (t) => {
    const { client, requests } = await oauthOverHttps(t, {
        '/oauth/v2/signin': response => response.writeHead(412).end(),
        '/oauth/v2/2fa/verify': response => response.writeHead(303, {
            Location: 'complete',
            'Set-Cookie': 'mfa=synthetic-accepted; Path=/oauth/v2/2fa; Secure; HttpOnly'
        }).end(),
        '/oauth/v2/2fa/complete': response => response.writeHead(200).end(),
        '/oauth/v2/authorize': (response, callback) => response.writeHead(302, { Location: callback.href }).end()
    })
    await assert.rejects(client.getCurrentAuth(), /two-factor/)
    const auth = await client.getAuth('synthetic-mfa').catch(error => error)
    assert.ok(requests.some(req => req.path === '/oauth/v2/2fa/verify' && req.method === 'POST' &&
        new URLSearchParams(req.body).get('2fa_code') === 'synthetic-mfa'))
    assert.deepEqual(requests.find(req => req.path === '/oauth/v2/2fa/complete'), {
        path: '/oauth/v2/2fa/complete', method: 'GET', body: '', cookie: 'mfa=synthetic-accepted'
    }, 'the verification POST must lead to a bodyless GET on the same origin')
    assert.equal(auth.access_token, 'synthetic-access')
})

test('2FA does not follow a cross-origin 303', async (t) => {
    const { client, requests, destinations } = await oauthOverHttps(t, {
        '/oauth/v2/signin': response => response.writeHead(412).end(),
        '/oauth/v2/2fa/verify': response => response.writeHead(303, {
            Location: 'https://other.example.invalid/complete'
        }).end()
    })
    await assert.rejects(client.getCurrentAuth(), /two-factor/)
    await assert.rejects(client.getAuth('synthetic-mfa'), /two-factor/)
    assert.deepEqual(requests.map(req => req.path), ['/oauth/v2/authorize', '/oauth/v2/signin', '/oauth/v2/2fa/verify'])
    assert.equal(destinations.length, 3)
})

test('sign-in exchanges a direct registered callback without fetching it or authorizing twice', async (t) => {
    const { client, requests, destinations } = await oauthOverHttps(t, {
        '/oauth/v2/signin': (response, callback) => response.writeHead(302, { Location: callback.href }).end()
    })
    const auth = await client.getCurrentAuth().catch(error => error)
    assert.deepEqual(requests.map(req => req.path), ['/oauth/v2/authorize', '/oauth/v2/signin', '/oauth/token'])
    assert.equal(destinations.length, 3)
    assert.equal(new URLSearchParams(requests.at(-1).body).get('code'), 'synthetic-code')
    assert.equal(auth.access_token, 'synthetic-access')
})

test('sign-in rejects a direct callback with the wrong state before exchanging the code', async (t) => {
    const { client, requests, destinations } = await oauthOverHttps(t, {
        '/oauth/v2/signin': (response, callback) => {
            callback.searchParams.set('state', 'wrong-state')
            response.writeHead(302, { Location: callback.href }).end()
        }
    })
    await assert.rejects(client.getCurrentAuth(), /Failed to fetch OAuth token/)
    assert.deepEqual(requests.map(req => req.path), ['/oauth/v2/authorize', '/oauth/v2/signin'])
    assert.equal(destinations.length, 2)
})

test('a same-named HttpOnly cookie does not hide a readable CSRF cookie', async (t) => {
    const { client, requests } = await oauthOverHttps(t, {
        page: 'no CSRF value in HTML',
        cookies: [
            'csrf-token=synthetic-readable; Path=/; Secure',
            'csrf-token=synthetic-http-only; Path=/oauth/v2; Secure; HttpOnly'
        ],
        '/oauth/v2/signin': response => response.writeHead(200).end(),
        '/oauth/v2/authorize': (response, callback) => response.writeHead(302, { Location: callback.href }).end()
    })
    const auth = await client.getCurrentAuth().catch(error => error)
    assert.equal(requests[0]?.path, '/oauth/v2/authorize')
    const signin = requests.find(req => req.path === '/oauth/v2/signin')
    assert.ok(signin, 'login should submit the readable CSRF cookie instead of stopping before sign-in')
    assert.equal(new URLSearchParams(signin.body).get('csrf-token'), 'synthetic-readable')
    assert.equal(signin.cookie, 'csrf-token=synthetic-http-only; csrf-token=synthetic-readable')
    assert.equal(auth.access_token, 'synthetic-access')
})

test('OAuth keeps stage and status diagnostics without logging credentials or replies', async (t) => {
    const logs = []
    useLogger({ logInfo: (...args) => logs.push(args), logError: (...args) => logs.push(args) })

    const marker = {
        cookie: 'SYNTHETIC_SESSION_COOKIE',
        csrf: 'SYNTHETIC_CSRF_TOKEN',
        password: 'SYNTHETIC_PASSWORD',
        body: 'SYNTHETIC_REPLY_BODY',
        mfa: 'SYNTHETIC_MFA_CODE',
        code: 'SYNTHETIC_AUTH_CODE',
        token: 'SYNTHETIC_REFRESH_TOKEN'
    }
    const pending = new RingRestClient({ email: 'account@example.invalid', password: marker.password })
    t.after(() => pending.clearTimeouts())
    let responseToCode
    t.mock.method(globalThis, 'fetch', async (uri, options) => {
        const url = new URL(uri)
        assert.equal(url.origin, 'https://oauth.ring.com')
        switch (url.pathname) {
            case '/oauth/v2/authorize':
                if (url.searchParams.has('state')) {
                    responseToCode = `https://ring.com/signin/callback?code=${marker.code}&state=${url.searchParams.get('state')}`
                    return new Response(`<input name="csrf-token" value="${marker.csrf}">`, {
                        headers: [
                            ['Set-Cookie', `session=${marker.cookie}; Secure; HttpOnly`],
                            ['Set-Cookie', 'csrf-token=SYNTHETIC_HTTP_ONLY; HttpOnly; Secure']
                        ]
                    })
                }
                return new Response(null, { status: 302, headers: { Location: responseToCode } })
            case '/oauth/v2/signin': {
                const form = new URLSearchParams(options.body)
                assert.equal(form.get('csrf-token'), marker.csrf)
                assert.equal(form.get('password'), marker.password)
                assert.equal(options.headers.Cookie, `session=${marker.cookie}; csrf-token=SYNTHETIC_HTTP_ONLY`)
                return Response.json({ tsv_state: 'totp', message: marker.body }, { status: 412 })
            }
            case '/oauth/v2/2fa/verify': {
                assert.equal(options.redirect, 'manual')
                const valid = new URLSearchParams(options.body).get('2fa_code') === marker.mfa
                return Response.json({ message: marker.body }, { status: valid ? 200 : 401 })
            }
            case '/oauth/token':
                assert.equal(options.redirect, 'manual')
                assert.equal(new URLSearchParams(options.body).get('code'), marker.code)
                return Response.json({ refresh_token: marker.token })
            default:
                throw new Error('Unexpected OAuth request')
        }
    })
    await assert.rejects(pending.getCurrentAuth(), /two-factor/)
    assert.equal(pending.using2fa, true)
    await assert.rejects(pending.getAuth('invalid'), /two-factor/)
    const auth = await pending.getAuth(marker.mfa)
    assert.equal(pending.authConfig.rt, marker.token)
    assert.ok(auth.refresh_token)
    const refresh = new RingRestClient({ refreshToken: marker.token })
    t.mock.method(globalThis, 'fetch', async () => Response.json({
        message: marker.body
    }, { status: 401, headers: { 'Set-Cookie': `session=${marker.cookie}` } }))
    await assert.rejects(refresh.getCurrentAuth(), /Refresh token is not valid/)
    const output = inspect(logs, { depth: null, maxStringLength: null })
    assert.match(output, /credential submission: HTTP 412/)
    assert.match(output, /two-factor verification: HTTP 401/)
    assert.match(output, /two-factor verification: HTTP 200/)
    assert.match(output, /code exchange: HTTP 200/)
    assert.match(output, /refresh failed: HTTP 401/)
    for (const secret of Object.values(marker)) assert.ok(!output.includes(secret), 'secret reached diagnostics')
    assert.doesNotMatch(output, /SYNTHETIC_|session=|https:\/\//)
})

test('OAuth keeps cookie scope on relative redirects and consumes the exact callback locally', async (t) => {
    const client = new RingRestClient({ email: 'account@example.invalid', password: 'synthetic-password' })
    t.after(() => client.clearTimeouts())
    let callback
    const paths = []
    t.mock.method(globalThis, 'fetch', async (uri, options) => {
        const url = new URL(uri)
        assert.equal(url.origin, 'https://oauth.ring.com')
        assert.equal(options.redirect, 'manual')
        paths.push(url.pathname)
        switch (url.pathname) {
            case '/oauth/v2/authorize':
                if (!url.searchParams.has('state')) {
                    return new Response(null, { status: 302, headers: { Location: '/finish' } })
                }
                callback = new URL(url.searchParams.get('redirect_uri'))
                callback.search = new URLSearchParams({ state: url.searchParams.get('state'), code: 'synthetic-code' })
                return new Response(null, {
                    status: 302,
                    headers: [
                        ['Location', 'signin-page'],
                        ['Set-Cookie', 'session=synthetic-host; Secure; HttpOnly'],
                        ['Set-Cookie', 'parent=synthetic-parent; Domain=.Ring.Com; Path=/; Secure'],
                        ['Set-Cookie', 'foreign=synthetic-ignore; Domain=example.invalid; Path=/'],
                        ['Set-Cookie', 'too-wide=synthetic-ignore; Domain=com; Path=/'],
                        ['Set-Cookie', 'submit=synthetic-path; Path=/oauth/v2/signin; Secure'],
                        ['Set-Cookie', 'csrf-token=synthetic-http-only; HttpOnly; Secure'],
                        ['Set-Cookie', 'csrfToken=synthetic-form; Secure'],
                        ['Set-Cookie', 'obsolete=synthetic-delete; Path=/'],
                        ['Set-Cookie', 'expired=synthetic-ignore; Path=/; Expires=Thu, 01 Jan 1970 00:00:00 GMT']
                    ]
                })
            case '/oauth/v2/signin-page':
                assert.match(options.headers.Cookie, /session=synthetic-host/)
                assert.match(options.headers.Cookie, /parent=synthetic-parent/)
                assert.doesNotMatch(options.headers.Cookie, /submit=|foreign=|too-wide=|expired=/)
                return new Response('synthetic sign-in page', {
                    headers: { 'Set-Cookie': 'obsolete=; Max-Age=0; Path=/; Expires=Fri, 01 Jan 2099 00:00:00 GMT' }
                })
            case '/oauth/v2/signin':
                assert.match(options.headers.Cookie, /^submit=synthetic-path;/)
                assert.match(options.headers.Cookie, /csrf-token=synthetic-http-only/)
                assert.doesNotMatch(options.headers.Cookie, /obsolete=/)
                assert.equal(new URLSearchParams(options.body).get('csrf-token'), 'synthetic-form')
                return new Response('signed in')
            case '/finish':
                assert.equal(options.headers.Cookie, 'parent=synthetic-parent')
                return new Response(null, { status: 302, headers: { Location: callback.href } })
            case '/oauth/token':
                assert.equal(options.headers.Cookie, undefined)
                assert.equal(new URLSearchParams(options.body).get('code'), 'synthetic-code')
                return Response.json({ refresh_token: 'synthetic-refresh' })
            default:
                throw new Error('Unexpected OAuth request')
        }
    })
    await client.getCurrentAuth()
    assert.equal(client.authConfig.rt, 'synthetic-refresh')
    assert.deepEqual(paths, ['/oauth/v2/authorize', '/oauth/v2/signin-page', '/oauth/v2/signin',
        '/oauth/v2/authorize', '/finish', '/oauth/token'])
})

test('OAuth stops before fetching redirects outside its HTTPS origin or malformed locations', async (t) => {
    const cases = [
        ['different HTTPS host', 'https://other.example.invalid/signin'],
        ['different HTTPS port', 'https://oauth.ring.com:444/signin'],
        ['cross-origin relative reference', '//other.example.invalid/signin'],
        ['HTTP downgrade', 'http://oauth.ring.com/signin'],
        ['malformed authority', 'https://['],
        ['missing location', undefined]
    ]
    for (const [name, location] of cases) {
        await t.test(name, async (t) => {
            const client = new RingRestClient({ email: 'account@example.invalid', password: 'synthetic-password' })
            const fetch = t.mock.method(globalThis, 'fetch', async () => {
                const headers = new Headers({ 'Set-Cookie': 'session=synthetic-private; Secure; HttpOnly; Path=/' })
                if (location) headers.set('location', location)
                return new Response(null, { status: 302, headers })
            })
            await assert.rejects(client.getCurrentAuth(), /Failed to fetch OAuth token/)
            assert.equal(fetch.mock.callCount(), 1)
        })
    }
})

test('OAuth accepts a code only from its registered callback with the original state', async (t) => {
    for (const kind of ['wrong HTTPS origin', 'wrong callback path', 'wrong state', 'duplicate state']) {
        await t.test(kind, async (t) => {
            const client = new RingRestClient({ email: 'account@example.invalid', password: 'synthetic-password' })
            let target
            const fetch = t.mock.method(globalThis, 'fetch', async (uri) => {
                const url = new URL(uri)
                if (url.searchParams.has('state')) {
                    target = new URL('https://ring.com/signin/callback')
                    target.search = new URLSearchParams({ code: 'synthetic-code', state: url.searchParams.get('state') })
                    if (kind === 'wrong HTTPS origin') target.hostname = 'other.example.invalid'
                    if (kind === 'wrong callback path') target.pathname += '/other'
                    if (kind === 'wrong state') target.searchParams.set('state', 'incorrect')
                    if (kind === 'duplicate state') target.searchParams.append('state', 'duplicate')
                    return new Response('<input name="csrf-token" value="synthetic-csrf">')
                }
                if (url.pathname === '/oauth/v2/signin') return new Response('signed in')
                return new Response(null, { status: 302, headers: { Location: target.href } })
            })
            await assert.rejects(client.getCurrentAuth(), /Failed to fetch OAuth token/)
            assert.equal(fetch.mock.callCount(), 3)
        })
    }
})
