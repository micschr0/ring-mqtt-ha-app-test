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
import { isMainThread } from 'node:worker_threads'

if (!isMainThread) {
    assert.equal(process.env.SUPERVISOR_TOKEN, undefined)
    assert.equal(process.env.HASSIO_TOKEN, undefined)
    assert.equal(process.env.SUPERVISOR_SOCKET, undefined)
    assert.equal(process.env.HAMQTTUSER, undefined)
    assert.equal(process.env.HAMQTTPASS, undefined)
    assert.ok(!process.env.DEBUG)
} else if (process.env.RING_MQTT_CAMERA_FIXTURE) {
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
                    assert.equal(mqtt.hostname, 'core-mosquitto')
                    assert.equal(mqtt.port, '1883')
                    const explicit = process.env.RING_MQTT_CAMERA_FIXTURE === 'explicit local credentials'
                    assert.equal(config.data.brokerOptions.username, explicit ? 'explicit-user' : 'test:user')
                    assert.equal(config.data.brokerOptions.password, explicit ? 'synthetic' : 'synthetic-password')
                } else {
                    assert.equal(mqtt.protocol, 'mqtts:')
                    assert.equal(config.data.brokerOptions.rejectUnauthorized, true)
                    assert.ok(config.data.brokerOptions.ca.length)
                    assert.ok(config.data.brokerOptions.cert.length)
                    assert.ok(config.data.brokerOptions.key.length)
                }
                if (process.env.RING_MQTT_CAMERA_FIXTURE === 'camera debug on') {
                    const debug = createRequire(join(app, 'package.json'))('debug')
                    debug('ring-mqtt')(new Error('synthetic-ring-token'))
                    debug('ring-mqtt')('Attempting connection to MQTT broker... synthetic-mqtt-secret')
                    debug('ring-mqtt')('%s', 'synthetic-format-secret')
                    for (const namespace of ['ring-attr', 'ring-disc', 'ring-wrtc', 'ring-rtsp', 'ring-mqtt:extra']) {
                        assert.equal(debug.enabled(namespace), false)
                        debug(namespace)('Detected runmode: addon')
                    }
                }
                if (!process.env.RING_MQTT_CAMERA_FIXTURE.startsWith('camera')) {
                    process.stdout.write('Production entrypoint listening.\n', () => process.exit(0))
                    return
                }
                const { default: Camera } = await import(pathToFileURL(join(app, 'devices/camera.js')))
                const camera = new class extends Camera {
                    getSavedState() { return { snapshot: { mode: 'Disabled' } } }
                    setSavedState() {}
                    publishStreamState() {}
                }({ device: { id: 1, name: 'Synthetic camera', isDoorbot: true,
                    data: { device_id: '1', location_id: 'test' },
                    getHealth: async () => null,
                    onData: { subscribe() {} }, onNewNotification: { subscribe() {} }
                } }, [])
                const worker = camera.data.stream.live.worker
                const received = once(worker, 'message', { signal: AbortSignal.timeout(8000) })
                // Missing stream data elicits a worker reply without opening a Ring connection.
                worker.postMessage({ command: 'start' })
                const [message] = await received
                assert.match(message.data, /worker received start command/)
                await worker.terminate()
                process.stdout.write('Production entrypoint started the real camera worker without Supervisor or MQTT credentials.\n',
                    () => process.exit(0))
            } catch (error) {
                console.error(error)
                process.exit(1)
            }
        })
        return listen.call(this, 0, '127.0.0.1', ...args)
    }
} else {
    const source = resolve(process.argv[2] ?? '')
    const app = await fs.mkdtemp(join(tmpdir(), 'ring-camera-startup-'))
    try {
        for (const name of ['package.json', 'ring-mqtt.js', 'lib', 'devices', 'node_modules']) {
            await fs.symlink(join(source, name), join(app, name))
        }
        await fs.copyFile(new URL('../ring-mqtt/supervisor.mjs', import.meta.url), join(app, 'supervisor.mjs'))
        const recipe = await fs.readFile(new URL('../ring-mqtt/Dockerfile', import.meta.url), 'utf8')
        const [node, ...args] = JSON.parse(recipe.match(/^ENTRYPOINT (.+)$/m)[1])
        assert.equal(node, 'node')
        const run = promisify(execFile)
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
            { name: 'camera', url: local, requests: ['/info', '/services/mqtt'] },
            { name: 'explicit local credentials', url: 'mqtt://explicit-user:synthetic@core-mosquitto:1883',
                version: '2027.1.0', mqttOptions: '--keepalive=30', requests: ['/info', '/services/mqtt'] },
            { name: 'external TLS with CA and client certificate', url: tls,
                debug: false, mqttOptions: `--ca=${ca},--cert=${cert},--key=${key}`, requests: ['/info'] },
            { name: 'camera debug on', debug: true, requests: ['/info', '/services/mqtt'] },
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
        for (const [index, check] of checks.entries()) {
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
                    enable_cameras: check.name.startsWith('camera'), debug: check.debug
                }))
                const env = { ...process.env, RING_MQTT_CAMERA_FIXTURE: check.name, NODE_OPTIONS: '',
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
                if (index < 4) {
                    const { stdout, stderr } = await child
                    assert.match(stdout, /Production entrypoint (started the real camera worker|listening)/, `${check.name}: ${stderr}`)
                    if (check.debug) {
                        assert.match(stdout, /^ring-mqtt Detected runmode: addon$/m)
                        assert.match(stdout, /^ring-mqtt Successfully started the ring-mqtt web UI$/m)
                    } else {
                        assert.doesNotMatch(stdout, /^ring-mqtt /m)
                    }
                    assert.doesNotMatch(stderr, /\bring-(mqtt|attr|disc|wrtc|rtsp)\b/)
                    assert.doesNotMatch(stdout + stderr, /synthetic-(password|supervisor|legacy|ring-token|mqtt-secret|format-secret)/)
                    process.stdout.write(stdout)
                } else {
                    await assert.rejects(child, error => {
                        assert.equal(error.code, 1)
                        assert.match(error.stderr, check.failure ?? /Ring-MQTT startup blocked:/)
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
