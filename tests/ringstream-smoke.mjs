import assert from 'node:assert/strict'
import { once } from 'node:events'
import { execFile } from 'node:child_process'
import { mkdtemp, readFile, rm, stat } from 'node:fs/promises'
import { createServer } from 'node:http'
import { createConnection } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { pathToFileURL } from 'node:url'
import { promisify } from 'node:util'

const [payload, host] = process.argv.slice(2)
const load = (name) => import(pathToFileURL(join(payload, 'lib', name)))
const { default: config } = await load('config.js')
const { default: streamer } = await load('streamer.js')
await config.ready
const run = promisify(execFile)
const ffmpeg = (args) => run('/usr/bin/ffmpeg', ['-nostdin', '-loglevel', 'error', ...args], { timeout: 15_000 })

function describe(credentials) {
    return new Promise((resolve, reject) => {
        const socket = createConnection({ host, port: 8554 })
        socket.setTimeout(3000, () => socket.destroy(new Error('RTSP timeout')))
        socket.once('error', reject)
        socket.once('connect', () => {
            const header = credentials ? `Authorization: Basic ${Buffer.from(credentials).toString('base64')}\r\n` : ''
            socket.write(`DESCRIBE rtsp://${host}:8554/unknown RTSP/1.0\r\nCSeq: 1\r\n${header}\r\n`)
        })
        socket.once('data', (data) => {
            resolve(data.toString().split(' ')[1])
            socket.destroy()
        })
    })
}

const fixture = await mkdtemp(join(tmpdir(), 'ring-event-'))
const recording = join(fixture, 'synthetic.mp4')
let video
const source = createServer((request, response) => {
    if (request.url !== '/event.mp4?signature=synthetic') {
        response.writeHead(404).end()
        return
    }
    response.writeHead(200, { 'Content-Length': video.length, 'Content-Type': 'video/mp4' }).end(video)
})
let closed
try {
    await ffmpeg(['-f', 'lavfi', '-i', 'testsrc2=size=128x72:rate=12',
        '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000', '-t', '4',
        '-c:v', 'libx264', '-g', '12', '-c:a', 'aac', '-movflags', '+faststart', recording])
    video = await readFile(recording)
    source.listen(0, '127.0.0.1')
    await once(source, 'listening')
    const recordingUrl = `http://127.0.0.1:${source.address().port}/event.mp4?signature=synthetic`
    config.data.livestream_pass = 'synthetic/p@ss'
    await streamer.init([{
        deviceId: 'synthetic',
        deviceData: { name: 'Synthetic camera' },
        device: { id: 1 },
        getStreamVideoCodec: () => 'h264',
        getEventRecording: async () => ({ recordingUrl }),
        onStreamState: () => {}
    }])
    assert.ok(streamer.process, 'ringstream helper was not started')
    closed = once(streamer.process, 'close')
    for (let attempt = 0; attempt < 100 && !streamer.socket; ++attempt) {
        await delay(50)
    }
    assert.ok(streamer.socket, 'ringstream did not connect to its Node control socket')
    await assert.rejects(new Promise((resolve, reject) => {
        const socket = new WebSocket('ws://127.0.0.1:51883/ringstream')
        socket.addEventListener('open', () => { socket.close(); resolve() }, { once: true })
        socket.addEventListener('error', () => reject(new Error('control handshake rejected')), { once: true })
    }), /control handshake rejected/)
    assert.equal(await describe(), '401')
    assert.equal(await describe('incorrect:incorrect'), '401')
    const { livestream_user: user, livestream_pass: password } = config.data
    // Unknown synthetic stream: valid credentials reach dispatch without Ring calls.
    assert.equal(await describe(`${user}:${password}`), '404')
    const url = new URL(`rtsp://${host}:8554/synthetic_event`)
    url.username = user
    url.password = password
    const decoded = join(fixture, 'decoded.yuv')
    await ffmpeg(['-rtsp_transport', 'tcp', '-i', url.href, '-frames:v', '2',
        '-pix_fmt', 'yuv420p', '-f', 'rawvideo', decoded])
    assert.equal((await stat(decoded)).size, 2 * 128 * 72 * 3 / 2)
} finally {
    streamer.shutdown()
    await closed
    if (source.listening) {
        source.closeAllConnections()
        await new Promise((resolve) => source.close(resolve))
    }
    await rm(fixture, { recursive: true, force: true })
}
