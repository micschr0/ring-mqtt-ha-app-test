// Based on tsightler/ring-mqtt v5.9.3 (MIT; see the upstream notice).
import { RingRestClient } from '@tsightler/ring-client-api/rest-client'
import utils from './utils.js'
import express from 'express'
import debugModule from 'debug'
import { webTemplate } from './web-template.js'
import { ingressAdminAllowed, ingressOnly, legacyIngressAuthenticated, supervisorRelease } from './app-security.js'

const debug = debugModule('ring-mqtt')

class WebService {
    constructor() {
        this.app = express()
        this.listener = null
        this.ringConnected = false
        this.pendingLogins = new Map()
        this.setupRoutes()
        utils.event.on('ring_api_state', async (state) => {
            this.ringConnected = state === 'connected'
            if (this.ringConnected && process.env.RUNMODE !== 'addon') {
                await this.stop()
            }
        })
    }

    setupRoutes() {
        this.app.disable('x-powered-by')
        if (process.env.RUNMODE === 'addon') {
            this.app.use(ingressOnly)
            this.app.get('/healthz', (req, res) => res.sendStatus(204))
            this.app.use((req, res, next) => {
                const version = process.env.RING_SUPERVISOR_VERSION
                const release = supervisorRelease(version)
                if (release >= 202612) {
                    const user = req.get('X-Remote-User-Id')
                    if (req.headersDistinct['x-remote-user-id']?.length === 1 &&
                        ingressAdminAllowed(version, user, req.get('X-Remote-User-Groups'))) {
                        res.locals.loginIdentity = user
                        return next()
                    }
                } else if (release > 0) {
                    const password = utils.config()?.legacy_ingress_password
                    if (typeof password === 'string' && password.length >= 24) {
                        if (legacyIngressAuthenticated(req.get('Authorization'), password)) {
                            res.locals.loginIdentity = 'app-admin'
                            return next()
                        }
                        res.set('WWW-Authenticate', 'Basic realm="Ring-MQTT app"')
                        return res.sendStatus(401)
                    }
                }
                return res.sendStatus(403)
            })
        }
        this.app.use(express.urlencoded({ extended: false, limit: '8kb', parameterLimit: 4, inflate: false }))
        this.app.use(express.json({ limit: '8kb', inflate: false }))

        this.app.get('/get-state', (req, res) => {
            res.json({ connected: this.ringConnected, displayName: this.displayName })
        })

        this.app.post('/submit-account', async (req, res) => {
            const user = this.loginUser(req, res.locals.loginIdentity)
            const { email, password } = req.body ?? {}
            if (!user || typeof email !== 'string' || !email || typeof password !== 'string' || !password) {
                return res.status(400).json({ error: 'Invalid account submission.' })
            }
            this.pendingLogins.delete(user)
            const client = new RingRestClient({
                email,
                password,
                controlCenterDisplayName: this.displayName,
                systemId: this.systemId
            })
            const login = { client }
            this.pendingLogins.set(user, login)
            setTimeout(() => {
                if (this.pendingLogins.get(user) === login) this.pendingLogins.delete(user)
            }, 5 * 60_000).unref()
            try {
                const token = (await client.getCurrentAuth()).refresh_token
                if (this.pendingLogins.get(user) === login && token) {
                    utils.event.emit('generated_token', token)
                    return res.json({ success: true })
                }
            } catch {
                if (this.pendingLogins.get(user) === login && client.using2fa) {
                    login.requires2fa = true
                    return res.json({ requires2fa: true })
                }
            } finally {
                client.clearTimeouts()
                if (!client.using2fa && this.pendingLogins.get(user) === login) {
                    this.pendingLogins.delete(user)
                }
            }
            return res.status(400).json({ error: 'Ring sign-in failed. Check your credentials and try again.' })
        })

        this.app.post('/submit-code', async (req, res) => {
            const user = this.loginUser(req, res.locals.loginIdentity)
            const { code } = req.body ?? {}
            const login = user && this.pendingLogins.get(user)
            if (!login?.requires2fa || typeof code !== 'string' || !code) {
                return res.status(400).json({ error: 'No active sign-in. Start signing in again.' })
            }
            if (login.submitting) {
                return res.status(409).json({ error: 'A code is already being checked.' })
            }
            login.submitting = true
            try {
                const token = (await login.client.getAuth(code)).refresh_token
                if (this.pendingLogins.get(user) === login && token) {
                    this.pendingLogins.delete(user)
                    utils.event.emit('generated_token', token)
                    return res.json({ success: true })
                }
            } catch {
                // Ring responses may contain confidential request details.
            } finally {
                login.submitting = false
            }
            return res.status(400).json({ error: 'Ring did not accept the code.' })
        })

        this.app.get(/.*/, (req, res) => res.send(webTemplate))
        this.app.use((error, req, res, next) => {
            if (res.headersSent) return next(error)
            const status = error.status >= 400 && error.status < 500 ? error.status : 500
            res.status(status).json({ error: 'The request could not be processed.' })
        })
    }

    loginUser(req, identity = '') {
        const nonce = req.get('X-Ring-Mqtt-Login')
        if (!nonce || !/^[a-f0-9]{32}$/.test(nonce)) return undefined
        const fetchSite = req.get('Sec-Fetch-Site')
        if (fetchSite && fetchSite !== 'same-origin') return undefined
        return `${identity}:${nonce}`
    }

    async start(systemId) {
        if (this.listener) return
        this.systemId = systemId
        this.displayName = `${process.env.RUNMODE === 'addon' ? 'ring-mqtt-addon' : 'ring-mqtt'}-${systemId.slice(-5)}`
        this.listener = this.app.listen(55123, () => debug('Successfully started the ring-mqtt web UI'))
    }

    async stop() {
        if (this.listener) {
            await this.listener.close()
            this.listener = null
            this.pendingLogins.clear()
        }
    }
}

export default new WebService()
