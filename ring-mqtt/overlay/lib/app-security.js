import { createHash, randomBytes, timingSafeEqual } from 'node:crypto'
import { readFile, writeFile } from 'node:fs/promises'

// Supervisor's documented Ingress peer on the Home Assistant Docker bridge.
const supervisorPeer = '172.30.32.2'

export function ingressOnly(req, res, next) {
    const peer = req.socket.remoteAddress
    if (peer !== supervisorPeer && peer !== `::ffff:${supervisorPeer}`) {
        return res.sendStatus(403)
    }
    res.set('Cache-Control', 'no-store')
    return next()
}

export function supervisorRelease(version) {
    const release = /^(\d{4})\.(\d{1,2})\.\d+$/.exec(version ?? '')
    return release ? Number(release[1]) * 100 + Number(release[2]) : 0
}

export function ingressAdminAllowed(version, user, groups) {
    return supervisorRelease(version) >= 202612 &&
        /^[a-f0-9]{32}$/.test(user ?? '') && (groups ?? '').split(',').includes('system-admin')
}

export function legacyIngressAuthenticated(authorization, password) {
    if (typeof password !== 'string' || password.length < 24) return false
    const basic = /^Basic ([a-z0-9+/]+={0,2})$/i.exec(authorization ?? '')
    if (!basic) return false
    const hash = (value) => createHash('sha256').update(value).digest()
    return timingSafeEqual(hash(Buffer.from(basic[1], 'base64')), hash(`app-admin:${password}`))
}

export function mqttTransportAllowed(url, insecureOptIn) {
    if (url.protocol === 'mqtts:') {
        return true
    }
    return url.protocol === 'mqtt:' &&
        (url.hostname === 'core-mosquitto' || insecureOptIn === true)
}

export function mqttOptionsAllowed(endpoint, options, proxy = process.env.MQTTJS_SOCKS_PROXY) {
    // MQTT.js can replace the selected endpoint on reconnect. Keep overrides behind opt-in.
    if ('servers' in options || 'unixSocket' in options || 'protocol' in options ||
        'host' in options || 'hostname' in options || 'servername' in options ||
        'rejectUnauthorized' in options && options.rejectUnauthorized !== true) {
        return false
    }
    return mqttTransportAllowed(endpoint, false) &&
        (endpoint.protocol !== 'mqtt:' || !(options.socksProxy || proxy))
}

export function go2rtcFileConfig(config) {
    // Go2rtc interpolates ${...} before parsing files. JSON Unicode escapes keep values literal.
    return JSON.stringify(config).replaceAll('$', '\\u0024')
}

export function maskRtspCredentials(message) {
    return String(message).replace(/(rtsps?:\/\/)[^/\s"@]+@/gi, '$1[redacted]@')
}

export function rtspUserInfo({ livestream_user, livestream_pass }) {
    return livestream_user && livestream_pass
        ? `${encodeURIComponent(livestream_user)}:${encodeURIComponent(livestream_pass)}@`
        : ''
}

export async function configureRtspCredentials(config, file) {
    if (config.livestream_user && config.livestream_pass) {
        return
    }
    if (config.livestream_user || config.livestream_pass) {
        throw new Error('Specify both RTSP credentials or leave both blank for generated credentials.')
    }

    try {
        await writeFile(file, randomBytes(32).toString('hex'), { mode: 0o600, flag: 'wx' })
    } catch (error) {
        if (error.code !== 'EEXIST') {
            throw error
        }
    }
    const password = await readFile(file, 'utf8')
    if (!/^[a-f0-9]{64}$/.test(password)) {
        throw new Error('Invalid stored RTSP credentials. Restore them or remove the file while the app is stopped.')
    }
    config.livestream_user = 'ring-mqtt'
    config.livestream_pass = password
}
