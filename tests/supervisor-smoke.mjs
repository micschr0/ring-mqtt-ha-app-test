import { createServer } from 'node:http'

const responses = new Map([
    ['/info', { supervisor: '2026.12.0', hostname: 'synthetic-ha' }],
    ['/services/mqtt', { host: 'core-mosquitto', port: 1883, username: 'synthetic', password: 'synthetic' }],
])

createServer((request, response) => {
    if (request.headers.authorization !== 'Bearer synthetic-supervisor-token') {
        response.writeHead(401).end()
        return
    }
    const data = responses.get(request.url)
    if (request.method !== 'GET' || !data) {
        response.writeHead(404).end()
        return
    }
    response.writeHead(200, { 'Content-Type': 'application/json' })
    response.end(JSON.stringify({ result: 'ok', data }))
}).listen(80, '0.0.0.0')
