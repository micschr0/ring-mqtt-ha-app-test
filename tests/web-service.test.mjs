import assert from 'node:assert/strict'
import { copyFile, mkdir, mkdtemp, rm, symlink, writeFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { mock, test } from 'node:test'
import { fileURLToPath, pathToFileURL } from 'node:url'

const overlay = new URL('../ring-mqtt/overlay/', import.meta.url)

test('the Ingress login routes preserve sign-in state per browser and never return tokens', async (t) => {
    const root = await mkdtemp(join(tmpdir(), 'ring-login-'))
    t.after(() => rm(root, { recursive: true }))
    await mkdir(join(root, 'lib'))
    await symlink(fileURLToPath(new URL('node_modules/', overlay)), join(root, 'node_modules'))
    await copyFile(new URL('package.json', overlay), join(root, 'package.json'))
    for (const name of ['app-security.js', 'web-service.js']) {
        await copyFile(new URL(`lib/${name}`, overlay), join(root, 'lib', name))
    }
    await writeFile(join(root, 'lib/utils.js'), `import { EventEmitter } from 'node:events'
export default { event: new EventEmitter(), config: () => ({}) }
`)
    await writeFile(join(root, 'lib/web-template.js'), `export const webTemplate = '<h1>Synthetic sign-in</h1>'`)

    class SyntheticClient {
        constructor({ email }) {
            this.email = email
        }

        async getCurrentAuth() {
            if (this.email === 'single@example.invalid') {
                return { refresh_token: 'synthetic-single-token' }
            }
            this.using2fa = true
            throw new Error('Private synthetic auth response')
        }

        async getAuth(code) {
            if (code !== 'synthetic-code') throw new Error('Private MFA response')
            return { refresh_token: 'synthetic-mfa-token' }
        }

        clearTimeouts() {}
    }

    mock.module(`${pathToFileURL(join(root, 'node_modules')).href}/@tsightler/ring-client-api/lib/rest-client.js`, {
        namedExports: { RingRestClient: SyntheticClient },
    })
    for (const [key, value] of Object.entries({ RUNMODE: 'addon', RING_SUPERVISOR_VERSION: '2026.12.0' })) {
        const previous = process.env[key]
        process.env[key] = value
        t.after(() => {
            if (previous === undefined) delete process.env[key]
            else process.env[key] = previous
        })
    }
    const { default: webService } = await import(pathToFileURL(join(root, 'lib/web-service.js')))
    const { default: utils } = await import(pathToFileURL(join(root, 'lib/utils.js')))
    const tokens = []
    utils.event.on('generated_token', (token) => tokens.push(token))
    const server = createServer((req, res) => {
        // Model a request already proxied by Supervisor on this synthetic socket.
        Object.defineProperty(req.socket, 'remoteAddress', { value: '172.30.32.2', configurable: true })
        webService.app(req, res)
    })
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
    t.after(() => server.close())
    const base = `http://127.0.0.1:${server.address().port}`
    const nonce = 'a'.repeat(32)
    const admin = { 'X-Remote-User-Id': 'c'.repeat(32), 'X-Remote-User-Groups': 'system-admin' }
    async function post(path, body, login = nonce) {
        return fetch(`${base}/${path}`, {
            method: 'POST',
            headers: { ...admin, 'X-Ring-Mqtt-Login': login },
            body: new URLSearchParams(body),
        })
    }

    assert.equal((await fetch(`${base}/healthz`)).status, 204)
    assert.equal((await fetch(`${base}/get-state`)).status, 403)
    assert.equal((await fetch(`${base}/get-state`, {
        headers: { ...admin, 'X-Remote-User-Groups': 'system-users' },
    })).status, 403)
    const state = await fetch(`${base}/get-state`, { headers: admin })
    assert.equal(state.headers.get('Cache-Control'), 'no-store')
    assert.deepEqual(await state.json(), { connected: false })
    const account = await post('submit-account', { email: 'mfa@example.invalid', password: 'synthetic' })
    assert.deepEqual(await account.json(), { requires2fa: true })
    assert.equal((await post('submit-code', { code: 'synthetic-code' }, 'b'.repeat(32))).status, 400)
    const rejected = await post('submit-code', { code: 'wrong-synthetic-code' })
    assert.equal(rejected.status, 400)
    assert.doesNotMatch(await rejected.text(), /Private MFA response/)
    const accepted = await post('submit-code', { code: 'synthetic-code' })
    assert.deepEqual(await accepted.json(), { success: true })
    assert.equal((await post('submit-code', { code: 'synthetic-code' })).status, 400)
    const single = await post('submit-account', { email: 'single@example.invalid', password: 'synthetic' })
    assert.deepEqual(await single.json(), { success: true })
    assert.deepEqual(tokens, ['synthetic-mfa-token', 'synthetic-single-token'])

    process.env.RING_SUPERVISOR_VERSION = '2025.12.2'
    assert.equal((await fetch(`${base}/get-state`, { headers: admin })).status, 403)
    const secret = 'synthetic-legacy-only-secret'
    utils.config = () => ({ legacy_ingress_password: secret })
    const withoutPassword = await fetch(`${base}/get-state`, { headers: admin })
    assert.equal(withoutPassword.status, 401)
    assert.match(withoutPassword.headers.get('www-authenticate'), /^Basic /)
    const authenticate = (password) => ({
        ...admin,
        Authorization: `Basic ${Buffer.from(`app-admin:${password}`).toString('base64')}`,
    })
    assert.equal((await fetch(`${base}/get-state`, { headers: authenticate('wrong') })).status, 401)
    assert.deepEqual(await (await fetch(`${base}/get-state`, {
        headers: authenticate(secret),
    })).json(), { connected: false })
})
