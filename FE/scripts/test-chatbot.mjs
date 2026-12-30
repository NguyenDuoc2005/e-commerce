// Exercise the actual TS transports in memory. No browser, real fetch or new dependency.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { webcrypto } from 'node:crypto'
import vm from 'node:vm'
import ts from 'typescript'

const root = new URL('../src/services/chatbot/', import.meta.url)
function load(name, globals = {}, cache = new Map()) {
  if (cache.has(name)) return cache.get(name)
  const source = readFileSync(new URL(name + '.ts', root), 'utf8')
  const code = ts.transpileModule(source, { compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022
  }}).outputText
  const module = { exports: {} }
  cache.set(name, module.exports)
  const context = vm.createContext({
    module, exports: module.exports, AbortController, crypto: webcrypto,
    setTimeout, clearTimeout,
    require: (path) => {
      assert.ok(path.startsWith('./'), 'No external modules in chatbot transports')
      return load(path.slice(2), globals, cache)
    },
    fetch: () => { throw new Error('Real network disabled') }, ...globals
  })
  vm.runInContext(code, context, { filename: fileURLToPath(new URL(name + '.ts', root)) })
  return module.exports
}

let passed = 0
async function test(name, run) {
  await run()
  passed += 1
  console.log('PASS ' + name)
}
const signal = () => new AbortController().signal
const response = (status, data) => ({
  ok: status >= 200 && status < 300, status,
  headers: { get: () => status === 429 ? '3600' : null },
  json: async () => ({ data })
})

await test('POST is not automatically retried; explicit retry preserves text/key', async () => {
  const calls = []
  const { createChatbotClient } = load('client', { fetch: async (...args) => {
    calls.push(args)
    return response(calls.length === 1 ? 503 : 200, { remainingToday: 19 })
  }})
  const client = createChatbotClient('http://gateway.test/api/v1', () => 'fixture-access')
  await assert.rejects(client.send('conversation', 'fixture question', 'fixture-key', signal()),
    (error) => error.status === 503)
  assert.equal(calls.length, 1)
  await client.send('conversation', 'fixture question', 'fixture-key', signal())
  assert.equal(calls[0][1].body, calls[1][1].body)
  assert.equal(calls[0][1].headers['Idempotency-Key'], calls[1][1].headers['Idempotency-Key'])
  assert.equal(calls[0][1].redirect, 'error')
  assert.equal(calls[0][1].cache, 'no-store')
  assert.equal(calls[0][1].credentials, 'omit')
  assert.equal(calls[0][1].headers['X-User-Id'], undefined)
  assert.equal(calls[0][1].headers['X-Gateway-Token'], undefined)
})

await test('missing session rejects before any fetch', async () => {
  let called = false
  const { createChatbotClient } = load('client', { fetch: () => { called = true } })
  await assert.rejects(createChatbotClient('/api/v1', () => null).quota(),
    (error) => error.status === 401)
  assert.equal(called, false)
})

await test('each call reads current session; cursor encoded and quota read-only GET', async () => {
  const calls = []
  let token = 'first-fixture'
  const { createChatbotClient } = load('client', { fetch: async (...args) => {
    calls.push(args)
    return response(200, { items: [], nextCursor: null })
  }})
  const client = createChatbotClient('/api/v1/', () => token)
  await client.conversations('opaque+cursor=')
  token = 'second-fixture'
  await client.quota()
  assert.match(calls[0][0], /cursor=opaque%2Bcursor%3D$/)
  assert.equal(calls[0][1].headers.Authorization, 'Bearer first-fixture')
  assert.equal(calls[1][1].headers.Authorization, 'Bearer second-fixture')
  assert.equal(calls[1][1].method, 'GET')
  assert.equal(calls[1][1].body, undefined)
})

await test('429 retry delay and empty DELETE response are handled', async () => {
  const { createChatbotClient } = load('client', { fetch: async (url, options) =>
    response(options.method === 'DELETE' ? 204 : 429) })
  const client = createChatbotClient('/api/v1', () => 'fixture')
  await assert.rejects(client.quota(), (error) => error.status === 429 && error.retryAfter === 3600)
  assert.equal(await client.remove('fixture-id'), undefined)
})

await test('abort reaches fetch; transport error exposes no raw upstream text', async () => {
  const { createChatbotClient } = load('client', { fetch: async (url, options) => {
    assert.equal(options.signal.aborted, true)
    throw new Error('private upstream body must not escape')
  }})
  const controller = new AbortController()
  controller.abort()
  await assert.rejects(createChatbotClient('/api/v1', () => 'fixture')
    .send('id', 'question', 'key', controller.signal), (error) =>
    error.status === 0 && !error.message.includes('private'))
})

const demoGlobals = { setTimeout: (callback) => { callback(); return 0 } }
await test('demo uses memory only, replays once and delete does not refund quota', async () => {
  const { createDemoClient } = load('demo', demoGlobals)
  const client = createDemoClient()
  const row = await client.create()
  const first = await client.send(row.id, 'giay', 'same-key', signal())
  const replay = await client.send(row.id, 'giay', 'same-key', signal())
  assert.equal(first, replay)
  assert.equal((await client.quota()).remainingToday, 19)
  assert.equal((await client.messages(row.id)).items.length, 2)
  await assert.rejects(client.send(row.id, 'changed', 'same-key', signal()),
    (error) => error.status === 409)
  await client.remove(row.id)
  await assert.rejects(client.messages(row.id), (error) => error.status === 404)
  assert.equal((await client.quota()).remainingToday, 19)
  assert.equal((await createDemoClient().quota()).remainingToday, 20)
})

await test('demo blocks message 21 with no reset on new conversation', async () => {
  const { createDemoClient } = load('demo', demoGlobals)
  const client = createDemoClient()
  const row = await client.create()
  for (let i = 0; i < 20; i++) await client.send(row.id, 'fixture', 'key-' + i, signal())
  const next = await client.create()
  await assert.rejects(client.send(next.id, 'fixture', 'key-next', signal()),
    (error) => error.status === 429)
})

await test('delete during in-flight demo cannot restore messages', async () => {
  let finish
  const { createDemoClient } = load('demo', { setTimeout: (callback) => { finish = callback } })
  const client = createDemoClient()
  const row = await client.create()
  const sending = client.send(row.id, 'fixture', 'key', signal())
  await client.remove(row.id)
  finish()
  await assert.rejects(sending, (error) => error.status === 404)
  assert.equal((await client.conversations()).items.length, 0)
})

console.log(`${passed} chatbot transport/demo tests passed; real network disabled.`)
