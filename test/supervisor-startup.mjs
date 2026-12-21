import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { once } from 'node:events'
import * as fs from 'node:fs/promises'
import { createServer } from 'node:http'
import { createRequire } from 'node:module'
import net from 'node:net'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { mock } from 'node:test'
import { rootCertificates } from 'node:tls'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { promisify } from 'node:util'

if (process.env.RING_MQTT_SUPERVISOR_FIXTURE) {
    const app = process.cwd()
    mock.module('node:fs/promises', { namedExports: { ...fs,
        readFile: (path, ...args) => fs.readFile(path === '/data/options.json'
            ? join(app, 'options.json') : path, ...args),
        open: (path, ...args) => fs.open(path === '/data/ring-state.json'
            ? join(app, 'missing-synthetic-state') : path, ...args)
    } })
    const socketPath = process.env.SUPERVISOR_SOCKET
    const connect = net.Socket.prototype.connect
    net.Socket.prototype.connect = function (args) {
        assert.ok(socketPath && args[0]?.path === socketPath, 'Unexpected outbound connection')
        return connect.call(this, args)
    }
    const listen = net.Server.prototype.listen
    net.Server.prototype.listen = function (port, ...args) {
        assert.equal(port, 55123)
        this.once('listening', async () => {
            try {
                assert.equal(process.umask(), 0o077)
                assert.equal(process.env.SUPERVISOR_TOKEN, undefined)
                assert.equal(process.env.HASSIO_TOKEN, undefined)
                assert.equal(process.env.SUPERVISOR_SOCKET, undefined)
                const { default: config } = await import(pathToFileURL(join(app, 'lib/config.js')))
                const mqtt = new URL(config.data.mqtt_url)
                assert.equal(mqtt.username, '')
                assert.equal(mqtt.password, '')
                assert.equal(process.env.HAMQTTUSER, undefined)
                assert.equal(process.env.HAMQTTPASS, undefined)
                if (mqtt.protocol === 'mqtt:') {
                    assert.equal(mqtt.hostname.toLowerCase(), 'core-mosquitto')
                    assert.equal(mqtt.port, '1883')
                    const explicit = process.env.RING_MQTT_SUPERVISOR_FIXTURE === 'explicit local credentials'
                    assert.equal(config.data.brokerOptions.username, explicit ? 'explicit-user' : 'test:user')
                    assert.equal(config.data.brokerOptions.password, explicit ? 'synthetic' : 'synthetic-password')
                } else {
                    assert.equal(mqtt.protocol, 'mqtts:')
                    assert.equal(config.data.brokerOptions.rejectUnauthorized, true)
                    assert.ok(config.data.brokerOptions.ca.length)
                    assert.ok(config.data.brokerOptions.cert.length)
                    assert.ok(config.data.brokerOptions.key.length)
                }
                if (process.env.RING_MQTT_SUPERVISOR_FIXTURE === 'debug on') {
                    const debug = createRequire(join(app, 'package.json'))('debug')
                    debug('ring-mqtt')(new Error('synthetic-ring-token'))
                    debug('ring-mqtt')('Attempting connection to MQTT broker... synthetic-mqtt-secret')
                    debug('ring-mqtt')('%s', 'synthetic-format-secret')
                    for (const namespace of ['ring-attr', 'ring-disc', 'ring-wrtc', 'ring-rtsp', 'ring-mqtt:extra']) {
                        assert.equal(debug.enabled(namespace), false)
                        debug(namespace)('Detected runmode: addon')
                    }
                }
                const { default: streamer } = await import(pathToFileURL(join(app, 'lib/streamer.js')))
                assert.equal(streamer.started, false, 'Ring media starts only after discovery')
                process.stdout.write('Production entrypoint listening without a Ring token.\n', () => process.exit(0))
            } catch (error) {
                console.error(error)
                process.exit(1)
            }
        })
        return listen.call(this, 0, '127.0.0.1', ...args)
    }
} else {
    const source = resolve(process.argv[2] ?? '')
    const app = await fs.mkdtemp(join(tmpdir(), 'ring-supervisor-startup-'))
    try {
        for (const name of ['package.json', 'ring-mqtt.js', 'lib', 'devices', 'node_modules']) {
            await fs.symlink(join(source, name), join(app, name))
        }
        await fs.copyFile(new URL('../ring-mqtt/supervisor.mjs', import.meta.url), join(app, 'supervisor.mjs'))
        await fs.copyFile(new URL('../ring-mqtt/web-hardening.mjs', import.meta.url), join(app, 'web-hardening.mjs'))
        const recipe = await fs.readFile(new URL('../ring-mqtt/Dockerfile', import.meta.url), 'utf8')
        const [node, ...args] = JSON.parse(recipe.match(/^ENTRYPOINT (.+)$/m)[1])
        assert.equal(node, 'node')
        const run = promisify(execFile)
        const importProbe = join(app, 'import-order-probe')
        await fs.mkdir(join(importProbe, 'lib'), { recursive: true })
        await fs.copyFile(join(app, 'supervisor.mjs'), join(importProbe, 'supervisor.mjs'))
        await fs.writeFile(join(importProbe, 'lib', 'mqtt-options.js'), `
import assert from 'node:assert/strict'
assert.equal(process.umask(), 0o077, 'mqtt-options imported before umask 0077')
assert.equal(process.env.SUPERVISOR_SOCKET, undefined, 'mqtt-options imported before SUPERVISOR_SOCKET cleanup')
assert.equal(process.env.SUPERVISOR_TOKEN, undefined, 'mqtt-options imported before SUPERVISOR_TOKEN cleanup')
assert.equal(process.env.HASSIO_TOKEN, undefined, 'mqtt-options imported before HASSIO_TOKEN cleanup')
process.stdout.write('mqtt-options imported after cleanup\\n')
throw new Error('mqtt-options probe stop')
export function mqttOptions() { return {} }
`)
        const probeEnv = { ...process.env, NODE_OPTIONS: '',
            SUPERVISOR_SOCKET: join(importProbe, 'synthetic.sock'),
            SUPERVISOR_TOKEN: 'synthetic-probe-token', HASSIO_TOKEN: 'synthetic-legacy-token' }
        delete probeEnv.RING_MQTT_SUPERVISOR_FIXTURE
        await assert.rejects(run(process.execPath, [join(importProbe, 'supervisor.mjs')],
            { cwd: importProbe, timeout: 10000, env: probeEnv }), error => {
            assert.equal(error.code, 1)
            assert.equal(error.stdout.trim(), 'mqtt-options imported after cleanup')
            assert.match(error.stderr, /^Ring-MQTT startup blocked: invalid MQTT options\.$/m)
            assert.doesNotMatch(error.stdout + error.stderr,
                /AssertionError|synthetic-probe-token|synthetic-legacy-token/)
            return true
        })
        console.log('mqtt-options import order after cleanup passed')
        const socket = join(app, 'supervisor.sock')
        const ca = join(app, 'ca.pem')
        const cert = join(app, 'cert.pem')
        const key = join(app, 'key.pem')
        await fs.writeFile(ca, rootCertificates[0])
        await run('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes',
            '-subj', '/CN=synthetic', '-days', '1', '-out', cert, '-keyout', key])
        const broker = { host: 'core-mosquitto', port: 1883, ssl: false,
            username: 'test:user', password: 'synthetic-password' }
        const local = 'mqtt://auto_username:auto_password@core-mosquitto'
        const tls = 'mqtts://reader:synthetic@broker.invalid'
        const checks = [
            { name: 'default MQTT credentials', url: local, requests: ['/info', '/services/mqtt'], success: true },
            { name: 'explicit local credentials', url: 'mqtt://explicit-user:synthetic@core-mosquitto:1883',
                version: '2027.1.0', mqttOptions: '--keepalive=30', requests: ['/info', '/services/mqtt'], success: true },
            { name: 'mixed-case local broker and Supervisor service host', url: 'mqtt://auto_username:auto_password@Core-Mosquitto',
                broker: { host: 'CORE-MOSQUITTO' }, requests: ['/info', '/services/mqtt'], success: true },
            { name: 'external TLS with CA and client certificate', url: tls,
                debug: false, mqttOptions: `--ca=${ca},--cert=${cert},--key=${key}`, requests: ['/info'], success: true },
            { name: 'debug on', debug: true, requests: ['/info', '/services/mqtt'], success: true },
            { name: 'debug string rejected', debug: 'synthetic-invalid-debug', requests: [], failure: /debug must be a boolean/ },
            { name: 'debug null rejected', debug: null, requests: [], failure: /debug must be a boolean/ },
            { name: 'missing socket', noSocket: true, requests: [] },
            { name: 'old Supervisor', version: '2026.10.0', requests: ['/info'] },
            { name: 'missing version', version: null, requests: ['/info'] },
            { name: 'prerelease Supervisor', version: '2026.12.0b1', requests: ['/info'] },
            { name: 'Supervisor HTTP error', infoStatus: 503, requests: ['/info'] },
            { name: 'foreign plaintext host', url: 'mqtt://broker.invalid', requests: [] },
            { name: 'different plaintext port', url: `${local}:1884`, requests: [] },
            { name: 'TLS with automatic local credentials', url: 'mqtts://auto_username:auto_password@core-mosquitto', requests: [] },
            { name: 'plaintext SOCKS option', mqttOptions: '--socksProxy=socks5://proxy.invalid', requests: [] },
            { name: 'plaintext Unix socket option', mqttOptions: '--unixSocket=true', requests: [] },
            { name: 'plaintext native WebSocket option', mqttOptions: '--forceNativeWebSocket=true', requests: [] },
            { name: 'ambient SOCKS proxy', proxy: 'socks5://proxy.invalid', requests: [] },
            { name: 'wrong Supervisor MQTT host', broker: { host: 'broker.invalid' }, requests: ['/info', '/services/mqtt'] },
            { name: 'wrong Supervisor MQTT port', broker: { port: 8883 }, requests: ['/info', '/services/mqtt'] },
            { name: 'Supervisor MQTT TLS service', broker: { ssl: true }, requests: ['/info', '/services/mqtt'] },
            { name: 'missing Supervisor MQTT credentials', broker: { password: '' }, requests: ['/info', '/services/mqtt'] }
        ]
        for (const check of checks) {
            const requests = []
            const supervisor = createServer((request, response) => {
                assert.equal(request.method, 'GET')
                assert.equal(request.headers.authorization, undefined)
                requests.push(request.url)
                const data = request.url === '/info'
                    ? { supervisor: check.version === undefined ? '2026.12.0' : check.version, hostname: 'synthetic-ha' }
                    : { ...broker, ...check.broker }
                response.writeHead(request.url === '/info' ? check.infoStatus ?? 200 : 200)
                response.end(JSON.stringify({ result: 'ok', data }))
            })
            supervisor.listen(socket)
            await once(supervisor, 'listening')
            try {
                await fs.writeFile(join(app, 'options.json'), JSON.stringify({
                    mqtt_url: check.url ?? local, mqtt_options: check.mqttOptions ?? '',
                    enable_cameras: true, debug: check.debug
                }))
                const env = { ...process.env, RING_MQTT_SUPERVISOR_FIXTURE: check.name, NODE_OPTIONS: '',
                    DEBUG: '*', SUPERVISOR_TOKEN: 'synthetic-supervisor', HASSIO_TOKEN: 'synthetic-legacy' }
                delete env.HAMQTTUSER
                delete env.HAMQTTPASS
                delete env.MQTTJS_SOCKS_PROXY
                delete env.SUPERVISOR_SOCKET
                if (!check.noSocket) env.SUPERVISOR_SOCKET = socket
                if (check.proxy) env.MQTTJS_SOCKS_PROXY = check.proxy
                const child = run(process.execPath, [
                    '--experimental-test-module-mocks', '--import', fileURLToPath(import.meta.url), ...args
                ], { cwd: app, timeout: 20000, env })
                if (check.success) {
                    const { stdout, stderr } = await child
                    assert.match(stdout, /^Ring-MQTT launcher: Supervisor and MQTT options validated; starting the app\.$/m)
                    assert.match(stdout, /^Production entrypoint listening without a Ring token\.$/m, `${check.name}: ${stderr}`)
                    if (check.debug) {
                        assert.match(stdout, /^ring-mqtt Detected runmode: addon$/m)
                        assert.match(stdout, /^ring-mqtt Successfully started the ring-mqtt web UI$/m)
                    } else {
                        assert.doesNotMatch(stdout, /^ring-mqtt /m)
                    }
                    assert.doesNotMatch(stderr, /\bring-(mqtt|attr|disc|wrtc|rtsp)\b/)
                    assert.doesNotMatch(stdout + stderr, /synthetic-(password|supervisor|legacy|ring-token|mqtt-secret|format-secret)/)
                    console.log(`${check.name} passed`)
                } else {
                    await assert.rejects(child, error => {
                        assert.equal(error.code, 1)
                        assert.match(error.stderr, check.failure ?? /Ring-MQTT startup blocked:/)
                        assert.doesNotMatch(error.stdout, /Ring-MQTT launcher:/)
                        assert.doesNotMatch(error.stdout + error.stderr, /synthetic-(password|supervisor|legacy|invalid-debug)/)
                        return true
                    })
                    console.log(`Rejected: ${check.name}`)
                }
                assert.deepEqual(requests, check.requests, check.name)
            } finally {
                await new Promise(resolve => supervisor.close(resolve))
            }
        }
    } finally {
        await fs.rm(app, { recursive: true, force: true })
    }
}
