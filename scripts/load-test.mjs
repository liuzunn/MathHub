#!/usr/bin/env node
/**
 * Zero-dependency concurrent load probe for MathHub.
 *
 * Usage:
 *   node scripts/load-test.mjs --url http://localhost:8081/api/v1/health --requests 600 --concurrency 30
 *   node scripts/load-test.mjs --url http://localhost:8081/api/v1/competitions --requests 300 --concurrency 20
 *
 * For authenticated endpoints pass the session cookie explicitly:
 *   node scripts/load-test.mjs --url http://localhost:8081/api/v1/me --cookie "MATHHUB_SESSION=..."
 *
 * The script prints p50/p95/p99 latency, throughput and status counts, and exits 1
 * when any request fails so it can be used in a verification checklist.
 */
const args = process.argv.slice(2)

function option(name, fallback) {
  const index = args.indexOf(`--${name}`)
  return index >= 0 && args[index + 1] ? args[index + 1] : fallback
}

const url = option('url', 'http://localhost:8081/api/v1/health')
const total = Number(option('requests', '300'))
const concurrency = Number(option('concurrency', '20'))
const cookie = option('cookie', '')
const timeoutMs = Number(option('timeout', '15000'))

if (!Number.isFinite(total) || total < 1 || !Number.isFinite(concurrency) || concurrency < 1) {
  console.error('requests 与 concurrency 必须是正整数。')
  process.exit(2)
}

const latencies = []
const statuses = new Map()
const errors = []
let nextIndex = 0

async function worker() {
  while (true) {
    const index = nextIndex++
    if (index >= total) return
    const started = performance.now()
    try {
      const response = await fetch(url, {
        headers: cookie ? { Cookie: cookie } : {},
        signal: AbortSignal.timeout(timeoutMs),
      })
      await response.arrayBuffer()
      latencies.push(performance.now() - started)
      statuses.set(response.status, (statuses.get(response.status) || 0) + 1)
      if (!response.ok) errors.push(`HTTP ${response.status}`)
    } catch (error) {
      latencies.push(performance.now() - started)
      statuses.set('ERR', (statuses.get('ERR') || 0) + 1)
      errors.push(String(error).slice(0, 120))
    }
  }
}

function percentile(sorted, value) {
  if (!sorted.length) return 0
  const position = Math.min(sorted.length - 1, Math.ceil((value / 100) * sorted.length) - 1)
  return sorted[Math.max(position, 0)]
}

const startedAt = performance.now()
await Promise.all(Array.from({ length: concurrency }, () => worker()))
const elapsed = performance.now() - startedAt
const sorted = [...latencies].sort((left, right) => left - right)

console.log(`URL          ${url}`)
console.log(`Requests     ${total} (concurrency ${concurrency})`)
console.log(`Duration     ${(elapsed / 1000).toFixed(2)} s`)
console.log(`Throughput   ${(total / (elapsed / 1000)).toFixed(1)} req/s`)
console.log(`p50 / p95    ${percentile(sorted, 50).toFixed(1)} ms / ${percentile(sorted, 95).toFixed(1)} ms`)
console.log(`p99 / max    ${percentile(sorted, 99).toFixed(1)} ms / ${sorted[sorted.length - 1].toFixed(1)} ms`)
console.log(`Statuses     ${[...statuses.entries()].map(([status, count]) => `${status}:${count}`).join('  ')}`)

if (errors.length) {
  console.error(`\n失败 ${errors.length} 次，示例：${errors.slice(0, 5).join(' | ')}`)
  process.exit(1)
}
