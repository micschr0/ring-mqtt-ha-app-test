// App-side HTTP hardening for the pinned Ring-MQTT fork.
// Imported by supervisor.mjs before ring-mqtt.js; the fork stays unmodified.
import webService from './lib/web-service.js'

const securityHeaders = [
    ['Cache-Control', 'no-store'],
    ['X-Content-Type-Options', 'nosniff'],
    ['Referrer-Policy', 'no-referrer'],
    ['X-Frame-Options', 'SAMEORIGIN'],
    ['Permissions-Policy', 'camera=(), microphone=(), geolocation=()']
]

const app = webService.app
if (typeof app?.disable !== 'function' || typeof app?.handle !== 'function') {
    throw new Error('Ring-MQTT web service is unavailable for HTTP hardening')
}

app.disable('x-powered-by')
if (!app.__ringMqttWebHardening) {
    const handle = app.handle
    app.handle = function hardenedHandle(req, res, callback) {
        for (const [name, value] of securityHeaders) {
            res.setHeader(name, value)
        }
        res.removeHeader('X-Powered-By')
        return handle.call(this, req, res, callback)
    }
    app.__ringMqttWebHardening = true
}
