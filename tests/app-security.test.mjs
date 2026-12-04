import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { mkdtemp, rm, stat, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { configureRtspCredentials, go2rtcFileConfig, ingressAdminAllowed, ingressOnly, maskRtspCredentials, mqttOptionsAllowed, mqttTransportAllowed, rtspUserInfo } from '../ring-mqtt/overlay/lib/app-security.js'

test('Ingress accepts only the documented Supervisor transport peer', () => {
    for (const [peer, allowed] of [
        ['172.30.32.2', true],
        ['::ffff:172.30.32.2', true],
        ['172.30.32.5', false],
        ['127.0.0.1', false],
        ['::1', false],
        [undefined, false],
    ]) {
        const req = { socket: { remoteAddress: peer }, headers: { 'x-forwarded-for': '172.30.32.2' } }
        let reached = false
        let status
        const headers = {}
        ingressOnly(req, {
            sendStatus: (value) => { status = value },
            set: (name, value) => { headers[name] = value },
        }, () => { reached = true })
        assert.equal(reached, allowed, peer)
        assert.equal(status, allowed ? undefined : 403, peer)
        assert.equal(headers['Cache-Control'], allowed ? 'no-store' : undefined)
    }
})

test('direct requests from a real socket never reach the protected handler', async (t) => {
    const server = createServer((req, res) => {
        ingressOnly(req, { sendStatus: (status) => res.writeHead(status).end() }, () => {
            assert.fail('Direct request reached the protected handler')
        })
    })
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
    t.after(() => server.close())
    const response = await fetch(`http://127.0.0.1:${server.address().port}/get-state`)
    assert.equal(response.status, 403)
})

test('only TLS or the built-in Mosquitto alias is allowed by default', () => {
    for (const [url, optIn, expected] of [
        ['mqtt://core-mosquitto:1883', false, true],
        ['mqtt://core-mosquitto.example:1883', false, false],
        ['mqtt://broker.example:1883', false, false],
        ['mqtt://broker.example:1883', true, true],
        ['mqtts://broker.example:8883', false, true],
        ['mqtt://broker.example:1883', 'true', false],
        ['http://broker.example', true, false],
    ]) {
        assert.equal(mqttTransportAllowed(new URL(url), optIn), expected, url)
    }
})

test('RTSP discovery URLs preserve user information without changing URL structure', () => {
    const username = 'user:@#'
    const password = 'pass%/?'
    const auth = rtspUserInfo({ livestream_user: username, livestream_pass: password })
    const url = new URL(`rtsp://${auth}ring-mqtt:8554/camera_live`)
    assert.equal(decodeURIComponent(url.username), username)
    assert.equal(decodeURIComponent(url.password), password)
    assert.equal(url.host, 'ring-mqtt:8554')
    assert.equal(url.pathname, '/camera_live')
})

test('secure MQTT policy rejects failover targets and proxies for the local plaintext exception', () => {
    const local = new URL('mqtt://core-mosquitto')
    const remote = new URL('mqtts://broker.example')
    assert.equal(mqttOptionsAllowed(local, {}, ''), true)
    assert.equal(mqttOptionsAllowed(local, { servers: [{ host: 'outside.example' }] }, ''), false)
    assert.equal(mqttOptionsAllowed(local, { socksProxy: 'synthetic-proxy' }, ''), false)
    assert.equal(mqttOptionsAllowed(local, {}, 'synthetic-proxy'), false)
    assert.equal(mqttOptionsAllowed(remote, { ca: Buffer.from('CA') }, ''), true)
    assert.equal(mqttOptionsAllowed(remote, { rejectUnauthorized: false }, ''), false)
})

test('go2rtc file values stay literal under pre-parse variable expansion', () => {
    const config = { rtsp: { username: '${USER:}', password: 'a${B}c' } }
    const serialized = go2rtcFileConfig(config)
    assert.doesNotMatch(serialized, /\$\{/)
    assert.deepEqual(JSON.parse(serialized), config)
})

test('RTSP logging removes credentials without changing the MQTT payload', () => {
    const payload = JSON.stringify({ stream: 'rtsp://user:secret%40@ring-mqtt:8554/cam' })
    assert.equal(maskRtspCredentials(payload), '{"stream":"rtsp://[redacted]@ring-mqtt:8554/cam"}')
    assert.match(payload, /secret%40/)
})

test('only current Supervisor versions can authorize by asserted Ingress identity', () => {
    const admin = 'a'.repeat(32)
    const other = 'b'.repeat(32)
    assert.equal(ingressAdminAllowed('2025.12.2', admin, 'system-admin', [admin]), false)
    assert.equal(ingressAdminAllowed('2026.12.0', other, 'system-admin'), true)
    assert.equal(ingressAdminAllowed('2026.12.0', admin, 'system-users'), false)
    assert.equal(ingressAdminAllowed(undefined, admin, 'system-admin'), false)
})

test('default RTSP credentials persist privately across starts; invalid state fails closed', async (t) => {
    const directory = await mkdtemp(join(tmpdir(), 'ring-rtsp-'))
    t.after(() => rm(directory, { recursive: true }))
    const file = join(directory, 'rtsp-password')
    const fresh = {}
    await configureRtspCredentials(fresh, file)
    assert.match(fresh.livestream_pass, /^[a-f0-9]{64}$/)
    assert.equal((await stat(file)).mode & 0o777, 0o600)
    const restarted = {}
    await configureRtspCredentials(restarted, file)
    assert.deepEqual(restarted, fresh)
    const configured = { livestream_user: 'test', livestream_pass: 'synthetic-password' }
    await configureRtspCredentials(configured, file)
    assert.equal(configured.livestream_pass, 'synthetic-password')
    await assert.rejects(() => configureRtspCredentials({ livestream_user: 'test' }, file), /both RTSP credentials/)
    await writeFile(file, 'invalid')
    await assert.rejects(() => configureRtspCredentials({}, file), /Invalid stored RTSP/)
})
