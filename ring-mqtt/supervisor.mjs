import { readFile } from 'node:fs/promises'
import { get } from 'node:http'
import { hostname } from 'node:os'

process.umask(0o077)

const socketPath = process.env.SUPERVISOR_SOCKET
delete process.env.SUPERVISOR_SOCKET
delete process.env.SUPERVISOR_TOKEN
delete process.env.HASSIO_TOKEN

function request(path) {
    return new Promise((resolve, reject) => {
        get({ socketPath, path, agent: false, signal: AbortSignal.timeout(5000) }, resolve)
            .once('error', reject)
    }).then(async response => {
        if (response.statusCode !== 200) {
            response.destroy()
            throw new Error()
        }
        response.setEncoding('utf8')
        let body = ''
        for await (const chunk of response) body += chunk
        const { result, data } = JSON.parse(body)
        if (result !== 'ok') throw new Error()
        return data
    })
}

let failure = 'invalid MQTT options'
try {
    const { mqttOptions } = await import('./lib/mqtt-options.js')
    const options = JSON.parse(await readFile('/data/options.json', 'utf8'))
    if (options.debug !== undefined && typeof options.debug !== 'boolean') {
        failure = 'debug must be a boolean'
        throw new Error()
    }
    const mqtt = new URL(options.mqtt_url)
    const brokerHost = mqtt.hostname.toLowerCase()
    const plaintext = mqtt.protocol === 'mqtt:'
    const auto = mqtt.username === 'auto_username' || mqtt.password === 'auto_password'
    if (process.env.MQTTJS_SOCKS_PROXY) throw new Error()
    if (plaintext) {
        if (brokerHost !== 'core-mosquitto' || (mqtt.port || '1883') !== '1883') throw new Error()
        const brokerOptions = mqttOptions(mqtt.href, options.mqtt_options)
        if (brokerOptions.socksProxy || brokerOptions.unixSocket || brokerOptions.forceNativeWebSocket) {
            throw new Error()
        }
    } else if (mqtt.protocol !== 'mqtts:' || auto) {
        throw new Error()
    }

    failure = 'requires a working app socket and stable Supervisor 2026.12.0 or later'
    if (!socketPath) throw new Error()
    const info = await request('/info')
    const version = /^([1-9]\d{3})\.([1-9]|1[0-2])\.(0|[1-9]\d*)$/.exec(info?.supervisor)
    if (!version || Number(version[1]) * 12 + Number(version[2]) < 2026 * 12 + 12 ||
        typeof info?.hostname !== 'string' || !info.hostname) {
        throw new Error()
    }

    if (plaintext) {
        failure = 'Supervisor MQTT service must be core-mosquitto:1883 without TLS'
        const service = await request('/services/mqtt')
        if (typeof service?.host !== 'string' || service.host.toLowerCase() !== brokerHost ||
            service.port !== Number(mqtt.port || '1883') || service.ssl !== false) throw new Error()
        if (auto) {
            failure = 'Supervisor MQTT service did not supply credentials'
            if (typeof service.username !== 'string' || !service.username ||
                typeof service.password !== 'string' || !service.password) throw new Error()
            process.env.HAMQTTUSER = service.username
            process.env.HAMQTTPASS = service.password
        }
    }

    process.env.HAHOSTNAME = info.hostname
    process.env.ADDONHOSTNAME = hostname()
    process.env.RUNMODE = 'addon'
    process.env.DEBUG = ''
    if (options.debug === true) {
        failure = 'debug logging could not be initialized'
        const { default: debug } = await import('debug')
        // This namespace also logs raw errors and payloads. Emit only these exact status messages.
        const messages = new Set([
            'Detected runmode: addon',
            'Attempting connection to MQTT broker...',
            'Connection to MQTT broker lost. Attempting to reconnect...',
            'Attempting to reconnect to MQTT broker...',
            'Unable to connect to MQTT broker',
            'Successfully started the ring-mqtt web UI'
        ])
        debug.formatArgs = () => {}
        debug.log = function (...args) {
            if (this.namespace === 'ring-mqtt' && args.length === 1 && messages.has(args[0])) {
                process.stdout.write(`ring-mqtt ${args[0]}\n`)
            }
        }
        debug.enable('ring-mqtt')
        process.env.DEBUG = ''
    }
} catch {
    console.error(`Ring-MQTT startup blocked: ${failure}.`)
    process.exit(1)
}

console.info('Ring-MQTT launcher: Supervisor and MQTT options validated; starting the app.')
await import('./web-hardening.mjs')
await import('./ring-mqtt.js')
