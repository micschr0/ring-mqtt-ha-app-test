// Executable security checks against the prepared pinned Ring-MQTT fork.
// The fork source is not edited; web-hardening.mjs is copied beside it by
// test/fork-fixture.sh and imported here before exercising the web service.
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { once } from 'node:events'
import { createServer } from 'node:http'
import * as fs from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { promisify } from 'node:util'

const src = resolve(process.argv[2] ?? '')
assert.ok(src, 'usage: node test/fork-security.mjs <prepared fork source>')
const run = promisify(execFile)

process.env.RUNMODE = 'standard'
process.env.RINGMQTT_CONFIG = 'config.json'
delete process.env.MQTTJS_SOCKS_PROXY

const { default: config } = await import(pathToFileURL(join(src, 'lib/config.js')))
await config.ready
const { mqttOptions } = await import(pathToFileURL(join(src, 'lib/mqtt-options.js')))
const { default: utils } = await import(pathToFileURL(join(src, 'lib/utils.js')))
const { default: webService } = await import(pathToFileURL(join(src, 'lib/web-service.js')))
await import(pathToFileURL(join(src, 'web-hardening.mjs')))
const { default: state } = await import(pathToFileURL(join(src, 'lib/state.js')))

const adminId = 'a'.repeat(32)
const trustedPeers = ['172.30.32.2', '::ffff:172.30.32.2']
const adminHeaders = (extra = {}) => ({
    'x-synthetic-peer': '172.30.32.2',
    'x-remote-user-id': adminId,
    'x-remote-user-groups': 'system-admin',
    ...extra
})

function assertSecurityHeaders(response) {
    assert.equal(response.headers.get('cache-control'), 'no-store')
    assert.equal(response.headers.get('x-content-type-options'), 'nosniff')
    assert.equal(response.headers.get('referrer-policy'), 'no-referrer')
    assert.equal(response.headers.get('x-frame-options'), 'SAMEORIGIN')
    assert.equal(response.headers.get('permissions-policy'), 'camera=(), microphone=(), geolocation=()')
    assert.equal(response.headers.get('x-powered-by'), null)
}

async function startAppServer() {
    const server = createServer((req, res) => {
        const original = req.socket.__syntheticOriginalAddress ?? req.socket.remoteAddress
        Object.defineProperty(req.socket, '__syntheticOriginalAddress', {
            value: original, configurable: true
        })
        const peer = req.headers['x-synthetic-peer']
        delete req.headers['x-synthetic-peer']
        // Synthetic stand-in for the Supervisor ingress transport peer.
        Object.defineProperty(req.socket, 'remoteAddress', {
            value: typeof peer === 'string' ? peer : original, configurable: true
        })
        webService.app(req, res)
    })
    server.listen(0, '127.0.0.1')
    await once(server, 'listening')
    return server
}

async function check(name, fn) {
    await fn()
    console.log(`PASS ${name}`)
}

const server = await startAppServer()
const base = `http://127.0.0.1:${server.address().port}`
process.env.RUNMODE = 'addon'
webService.displayName = 'ring-mqtt-addon-test'
webService.ringConnected = false

try {
    await check('web-hardening headers, no X-Powered-By, and ingress UI', async () => {
        const page = await fetch(`${base}/`, { headers: adminHeaders() })
        assert.equal(page.status, 200)
        assertSecurityHeaders(page)
        assert.match(await page.text(), /<title>Ring-MQTT Authenticator<\/title>/)

        const stateResponse = await fetch(`${base}/get-state`, { headers: adminHeaders() })
        assert.equal(stateResponse.status, 200)
        assertSecurityHeaders(stateResponse)
        assert.deepEqual(await stateResponse.json(), {
            connected: false, displayName: 'ring-mqtt-addon-test'
        })

        const denied = await fetch(`${base}/get-state`)
        assert.equal(denied.status, 403)
        assertSecurityHeaders(denied)
    })

    await check('ingress peer and system-admin identity gates', async () => {
        for (const peer of trustedPeers) {
            const response = await fetch(`${base}/get-state`, {
                headers: adminHeaders({ 'x-synthetic-peer': peer })
            })
            assert.equal(response.status, 200, peer)
        }
        const grouped = await fetch(`${base}/get-state`, {
            headers: adminHeaders({ 'x-remote-user-groups': 'system-users,system-admin' })
        })
        assert.equal(grouped.status, 200)

        for (const peer of ['172.30.32.5', '127.0.0.1', '::1']) {
            const response = await fetch(`${base}/get-state`, {
                headers: adminHeaders({ 'x-synthetic-peer': peer })
            })
            assert.equal(response.status, 403, peer)
        }
        const direct = await fetch(`${base}/get-state`, {
            headers: {
                'x-remote-user-id': adminId,
                'x-remote-user-groups': 'system-admin',
                'x-forwarded-for': '172.30.32.2'
            }
        })
        assert.equal(direct.status, 403)

        for (const groups of ['system-users', 'system-admin-extra', '']) {
            const response = await fetch(`${base}/get-state`, {
                headers: adminHeaders({ 'x-remote-user-groups': groups })
            })
            assert.equal(response.status, 403, groups)
        }
        for (const user of [undefined, 'a'.repeat(31), 'z'.repeat(32)]) {
            const headers = adminHeaders()
            if (user === undefined) delete headers['x-remote-user-id']
            else headers['x-remote-user-id'] = user
            const response = await fetch(`${base}/get-state`, { headers })
            assert.equal(response.status, 403, String(user))
        }
    })

    await check('POST custom header and 8kb body limit', async () => {
        const form = new URLSearchParams({ email: 'test@example.invalid', password: 'synthetic' })
        const missing = await fetch(`${base}/submit-account`, {
            method: 'POST',
            headers: adminHeaders({ 'content-type': 'application/x-www-form-urlencoded' }),
            body: form
        })
        assert.equal(missing.status, 403)
        assertSecurityHeaders(missing)
        const wrong = await fetch(`${base}/submit-account`, {
            method: 'POST',
            headers: adminHeaders({
                'content-type': 'application/x-www-form-urlencoded',
                'x-ring-mqtt-login': '0'
            }),
            body: form
        })
        assert.equal(wrong.status, 403)

        const reached = await fetch(`${base}/submit-account`, {
            method: 'POST',
            headers: adminHeaders({
                'content-type': 'application/x-www-form-urlencoded',
                'x-ring-mqtt-login': '1'
            }),
            body: new URLSearchParams({ email: '', password: '' })
        })
        assert.equal(reached.status, 400)

        const oversized = await fetch(`${base}/submit-account`, {
            method: 'POST',
            headers: adminHeaders({
                'content-type': 'application/x-www-form-urlencoded',
                'x-ring-mqtt-login': '1'
            }),
            body: `email=${'a'.repeat(9000)}&password=synthetic`
        })
        assert.equal(oversized.status, 413)
        assertSecurityHeaders(oversized)
        assert.deepEqual(await oversized.json(), { error: 'Invalid login request.' })

        const oversizedJson = await fetch(`${base}/submit-account`, {
            method: 'POST',
            headers: adminHeaders({
                'content-type': 'application/json',
                'x-ring-mqtt-login': '1'
            }),
            body: JSON.stringify({ email: 'a'.repeat(9000), password: 'synthetic' })
        })
        assert.equal(oversizedJson.status, 413)
    })

    await check('login rate limiting: 10 per ingress user and 5-minute expiry', async () => {
        const originalCreateClient = webService.createClient
        const contacts = []
        webService.createClient = ({ email }) => {
            contacts.push(email)
            return {
                using2fa: false,
                async getCurrentAuth() { throw new Error('Synthetic rejection') },
                clearTimeouts() {}
            }
        }
        const realNow = Date.now
        const baseNow = realNow()
        let timeOffset = 0
        Date.now = () => baseNow + timeOffset
        try {
            webService.loginLimits.clear()
            const userA = 'b'.repeat(32)
            const userB = 'c'.repeat(32)
            const submit = async user => fetch(`${base}/submit-account`, {
                method: 'POST',
                headers: adminHeaders({
                    'x-remote-user-id': user,
                    'content-type': 'application/x-www-form-urlencoded',
                    'x-ring-mqtt-login': '1'
                }),
                body: new URLSearchParams({ email: `${user.slice(0, 4)}@example.invalid`, password: 'synthetic' })
            })
            for (let attempt = 0; attempt < 10; attempt++) {
                assert.equal((await submit(userA)).status, 400, `attempt ${attempt + 1}`)
            }
            assert.equal(contacts.length, 10)
            assert.equal((await submit(userA)).status, 429)
            assert.equal(contacts.length, 10)
            assert.equal((await submit(userB)).status, 400)
            assert.equal(contacts.length, 11)

            timeOffset = 299_999
            assert.equal((await submit(userA)).status, 429)
            timeOffset = 300_001
            assert.equal((await submit(userA)).status, 400)
            assert.equal(contacts.length, 12)
        } finally {
            Date.now = realNow
            webService.createClient = originalCreateClient
            webService.loginLimits.clear()
        }
    })

    await check('login attempts stay isolated per identity and never leak tokens', async () => {
        const originalCreateClient = webService.createClient
        const originalAcceptToken = webService.acceptToken
        const accepted = []
        webService.createClient = ({ email }) => ({
            using2fa: true,
            async getCurrentAuth() { throw new Error('Synthetic second factor required') },
            async getAuth(code) {
                if (code === '000000') throw new Error('Synthetic rejected code')
                return { refresh_token: `synthetic-refresh-${email}-${code}` }
            },
            clearTimeouts() {}
        })
        webService.acceptToken = async token => {
            accepted.push(token)
            return true
        }
        try {
            const userD = 'd'.repeat(32)
            const userE = 'e'.repeat(32)
            const post = (path, fields, user) => fetch(`${base}/${path}`, {
                method: 'POST',
                headers: adminHeaders({
                    'x-remote-user-id': user,
                    'content-type': 'application/x-www-form-urlencoded',
                    'x-ring-mqtt-login': '1'
                }),
                body: new URLSearchParams(fields)
            })
            const first = await post('submit-account',
                { email: 'first@example.invalid', password: 'synthetic' }, userD)
            assert.equal(first.status, 200)
            const firstBody = await first.json()
            assert.equal(firstBody.requires2fa, true)
            assert.ok(firstBody.attempt)
            const second = await post('submit-account',
                { email: 'second@example.invalid', password: 'synthetic' }, userE)
            assert.equal(second.status, 200)
            const secondBody = await second.json()
            assert.notEqual(secondBody.attempt, firstBody.attempt)

            const wrongOwner = await post('submit-code',
                { attempt: firstBody.attempt, code: '123456' }, userE)
            assert.equal(wrongOwner.status, 400)
            const wrongCode = await post('submit-code',
                { attempt: firstBody.attempt, code: '000000' }, userD)
            assert.equal(wrongCode.status, 400)

            const firstDone = await post('submit-code',
                { attempt: firstBody.attempt, code: '123456' }, userD)
            assert.equal(firstDone.status, 200)
            assert.deepEqual(await firstDone.json(), { success: true })
            const replay = await post('submit-code',
                { attempt: firstBody.attempt, code: '123456' }, userD)
            assert.equal(replay.status, 400)
            const secondDone = await post('submit-code',
                { attempt: secondBody.attempt, code: '654321' }, userE)
            assert.equal(secondDone.status, 200)
            assert.deepEqual(await secondDone.json(), { success: true })
            assert.deepEqual(accepted, [
                'synthetic-refresh-first@example.invalid-123456',
                'synthetic-refresh-second@example.invalid-654321'
            ])
        } finally {
            webService.createClient = originalCreateClient
            webService.acceptToken = originalAcceptToken
            webService.attempts.clear()
        }
    })
} finally {
    await new Promise(resolve => server.close(resolve))
    process.env.RUNMODE = 'standard'
}

await check('MQTT option denylist and TLS verification', async () => {
    assert.deepEqual(mqttOptions('mqtt://core-mosquitto'), {})
    for (const option of [
        '--protocol=ws', '--servers=outside.invalid', '--host=outside.invalid',
        '--hostname=outside.invalid', '--port=1884', '--path=/other',
        '--socketPath=/tmp/synthetic.sock', '--wsOptions=synthetic',
        '--checkServerIdentity=synthetic', '--lookup=synthetic', '--agent=synthetic'
    ]) {
        assert.throws(() => mqttOptions('mqtt://core-mosquitto', option),
            /Invalid MQTT advanced option/, option)
    }
    assert.throws(() => mqttOptions('mqtt://core-mosquitto', 'positional'),
        /Invalid MQTT advanced options/)
    assert.throws(() => mqttOptions('http://broker.example.invalid'),
        /Invalid MQTT transport/)

    const tls = mqttOptions('mqtts://broker.example.invalid')
    assert.equal(tls.rejectUnauthorized, true)
    assert.throws(() => mqttOptions('mqtts://broker.example.invalid', '--rejectUnauthorized=false'),
        /verification/)
    assert.throws(() => mqttOptions('mqtts://broker.example.invalid',
        '--key=/nonexistent/ring-mqtt-test.pem'), error => error.code === 'ENOENT')

    const dir = await fs.mkdtemp(join(tmpdir(), 'ring-mqtt-mqtt-options-'))
    try {
        const ca = join(dir, 'ca.pem')
        await fs.writeFile(ca, 'synthetic certificate fixture\n')
        assert.throws(() => mqttOptions('mqtt://core-mosquitto', `--ca=${ca}`),
            /MQTT TLS options require a TLS URL/)
    } finally {
        await fs.rm(dir, { recursive: true, force: true })
    }
})

await check('private state file 0600 and O_NOFOLLOW', async () => {
    const stateSource = await fs.readFile(join(src, 'lib/state.js'), 'utf8')
    assert.match(stateSource, /O_NOFOLLOW/)
    assert.match(stateSource, /chmod\(0o600\)/)
    assert.match(stateSource, /mode:\s*0o600/)

    const dir = await fs.mkdtemp(join(tmpdir(), 'ring-mqtt-state-check-'))
    try {
        const file = join(dir, 'ring-state.json')
        state.file = file
        state.valid = false
        state.data = { ring_token: '', systemId: '', devices: {}, discoveryTopics: {} }
        await fs.writeFile(file, JSON.stringify({
            systemId: 'synthetic-installation', devices: {}, discoveryTopics: {}
        }))
        await fs.chmod(file, 0o644)
        await state.loadStateData()
        assert.equal((await fs.stat(file)).mode & 0o777, 0o600)
        await state.saveStateFile()
        assert.equal((await fs.stat(file)).mode & 0o777, 0o600)

        const decoy = join(dir, 'decoy.json')
        const decoyText = '{"ring_token":"synthetic-decoy"}'
        await fs.writeFile(decoy, decoyText)
        await fs.chmod(decoy, 0o644)
        await fs.rm(file)
        await fs.symlink(decoy, file)
        await assert.rejects(() => state.loadStateData(), /Could not open private Ring state/)
        assert.equal(await fs.readFile(decoy, 'utf8'), decoyText)
        assert.equal((await fs.stat(decoy)).mode & 0o777, 0o644)
    } finally {
        await fs.rm(dir, { recursive: true, force: true })
    }
})

await check('environment filtering in config, mediaEnvironment, streamer and Go FFmpeg', async () => {
    const saved = {
        SUPERVISOR_TOKEN: process.env.SUPERVISOR_TOKEN,
        HASSIO_TOKEN: process.env.HASSIO_TOKEN,
        SUPERVISOR_SOCKET: process.env.SUPERVISOR_SOCKET,
        UNRELATED_SECRET: process.env.UNRELATED_SECRET
    }
    process.env.SUPERVISOR_TOKEN = 'synthetic-supervisor-token'
    process.env.HASSIO_TOKEN = 'synthetic-legacy-token'
    process.env.SUPERVISOR_SOCKET = '/run/supervisor/api/supervisor.sock'
    process.env.UNRELATED_SECRET = 'synthetic-unrelated-secret'
    try {
        assert.deepEqual(utils.mediaEnvironment(), { PATH: process.env.PATH })
    } finally {
        for (const [key, value] of Object.entries(saved)) {
            if (value === undefined) delete process.env[key]
            else process.env[key] = value
        }
    }

    const discoveryScript = `
import config from ${JSON.stringify(pathToFileURL(join(src, 'lib/config.js')).href)};
await config.ready;
config.data = {
    mqtt_url: 'mqtt://auto_username:auto_password@auto_hostname:1883',
    mqtt_options: ''
};
process.env.HAMQTTUSER = 'synthetic-mqtt-user';
process.env.HAMQTTPASS = 'synthetic-mqtt-password';
config.doMqttDiscovery();
const url = new URL(config.data.mqtt_url);
console.log(JSON.stringify({
    user: Object.hasOwn(process.env, 'HAMQTTUSER'),
    pass: Object.hasOwn(process.env, 'HAMQTTPASS'),
    host: url.hostname,
    port: url.port,
    hasUser: url.username !== '',
    hasPass: url.password !== ''
}));
`
    const discovery = await run(process.execPath, ['--input-type=module', '-e', discoveryScript], {
        cwd: src,
        timeout: 20000,
        env: {
            ...process.env, RUNMODE: 'standard', RINGMQTT_CONFIG: 'config.json',
            DEBUG: 'ring-mqtt', NODE_OPTIONS: ''
        }
    })
    assert.deepEqual(JSON.parse(discovery.stdout.trim().split('\n').at(-1)), {
        user: false, pass: false, host: 'core-mosquitto', port: '1883',
        hasUser: true, hasPass: true
    })
    assert.doesNotMatch(discovery.stdout + discovery.stderr,
        /synthetic-mqtt-(user|password)/)
    assert.match(discovery.stderr, /Discovered MQTT password: <hidden>/)

    const captureDir = await fs.mkdtemp(join(tmpdir(), 'ring-mqtt-streamer-env-'))
    const capture = join(captureDir, 'helper-env.json')
    const helper = join(src, 'ringstream', 'ringstream')
    try {
        await assert.rejects(() => fs.access(helper))
        await fs.writeFile(helper, `#!/usr/bin/env node
import { writeFileSync } from 'node:fs'
writeFileSync(${JSON.stringify(capture)}, JSON.stringify({
    args: process.argv.slice(2),
    env: process.env
}))
setInterval(() => {}, 1000)
`, { mode: 0o755 })
        const runner = `
const { default: config } = await import(${JSON.stringify(pathToFileURL(join(src, 'lib/config.js')).href)});
await config.ready;
config.data.livestream_user = 'synthetic-rtsp-user';
config.data.livestream_pass = 'synthetic/p@ss';
const { default: streamer } = await import(${JSON.stringify(pathToFileURL(join(src, 'lib/streamer.js')).href)});
streamer.startHelper();
const deadline = Date.now() + 8000;
while (true) {
    try {
        await (await import('node:fs/promises')).readFile(${JSON.stringify(capture)});
        break;
    } catch {}
    if (Date.now() > deadline) throw new Error('streamer helper did not start');
    await new Promise(resolve => setTimeout(resolve, 50));
}
streamer.shutdown();
await new Promise(resolve => setTimeout(resolve, 100));
`
        await run(process.execPath, ['--input-type=module', '-e', runner], {
            cwd: src,
            timeout: 20000,
            env: {
                ...process.env, RUNMODE: 'standard', RINGMQTT_CONFIG: 'config.json',
                SUPERVISOR_TOKEN: 'synthetic-supervisor-token',
                HASSIO_TOKEN: 'synthetic-legacy-token',
                MQTTJS_SOCKS_PROXY: 'socks5://synthetic.invalid',
                UNRELATED_SECRET: 'synthetic-unrelated-secret',
                NODE_OPTIONS: '', DEBUG: ''
            }
        })
        const captured = JSON.parse(await fs.readFile(capture, 'utf8'))
        for (const secret of ['synthetic-rtsp-user', 'synthetic/p@ss',
            'synthetic-supervisor-token', 'synthetic-legacy-token', 'synthetic-unrelated-secret']) {
            assert.ok(!captured.args.some(arg => arg.includes(secret)), 'credential in helper argv')
        }
        assert.deepEqual(Object.keys(captured.env).sort(),
            ['PATH', 'RING_RTSP_PASS', 'RING_RTSP_USER'])
        assert.equal(captured.env.PATH, process.env.PATH)
        assert.equal(captured.env.RING_RTSP_USER, 'synthetic-rtsp-user')
        assert.equal(captured.env.RING_RTSP_PASS, 'synthetic/p@ss')
    } finally {
        await fs.rm(helper, { force: true })
        await fs.rm(captureDir, { recursive: true, force: true })
    }

    const ffmpegSource = await fs.readFile(join(src, 'ringstream', 'ffmpeg.go'), 'utf8')
    assert.match(ffmpegSource, /cmd\.Env = \[\]string\{"PATH=" \+ os\.Getenv\("PATH"\)\}/)
    const goAuthTest = await fs.readFile(join(src, 'ringstream', 'auth_test.go'), 'utf8')
    assert.match(goAuthTest, /func TestMediaChildEnvironment/)
    assert.match(goAuthTest, /unexpected media environment/)

    const baseDevice = await fs.readFile(join(src, 'devices', 'base-ring-device.js'), 'utf8')
    assert.match(baseDevice, /maskedMessage \? maskedMessage : message/)
    const camera = await fs.readFile(join(src, 'devices', 'camera.js'), 'utf8')
    assert.match(camera, /'<camera_info>'/)
    assert.match(camera, /streamSourceUrlBase\}:8554\/\$\{this\.deviceId\}_live/)
})

console.log('All v6 fork security checks passed.')
