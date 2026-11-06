export type KnowledgeResource = { id: number; title: string; status: string }

export type GraphNode = {
  id: number
  nodeType: string
  name: string
  description: string | null
  courseId: number | null
  status: string
  createdBy?: number
  resources?: KnowledgeResource[]
}

export type GraphEdge = {
  id: number
  sourceNodeId: number
  targetNodeId: number
  relationType: string
}

export type GraphData = { courseId: number; nodes: GraphNode[]; edges: GraphEdge[] }

export type Course = {
  id: number
  code: string
  title: string
  description?: string | null
  ownerId?: number
  status?: string
}

export type ResourceItem = {
  id: number
  title: string
  status: string
  resourceType?: string
}

export const NODE_TYPES = ['concept', 'algorithm', 'tool', 'competition', 'course', 'resource'] as const

export const RELATION_TYPES = ['prerequisite', 'uses', 'applies_to', 'teaches', 'references'] as const

export const NODE_TYPE_LABELS: Record<string, string> = {
  concept: '概念',
  algorithm: '算法',
  tool: '工具',
  competition: '竞赛',
  course: '课程',
  resource: '资源',
}

export const RELATION_TYPE_LABELS: Record<string, string> = {
  prerequisite: '先修',
  uses: '使用',
  applies_to: '适用于',
  teaches: '讲授',
  references: '引用',
}

export const NODE_TYPE_COLORS: Record<string, string> = {
  concept: '#4976ef',
  algorithm: '#8b72f4',
  tool: '#22b8a6',
  competition: '#ef8b5a',
  course: '#d5629b',
  resource: '#8c9bb5',
}

const STATUS_LABELS: Record<string, string> = {
  published: '已发布',
  draft: '草稿',
  ready: '待发布',
  withdrawn: '已撤回',
  pending: '待审核',
}

export function nodeTypeLabel(nodeType: string): string {
  return NODE_TYPE_LABELS[nodeType] ?? nodeType
}

export function relationTypeLabel(relationType: string): string {
  return RELATION_TYPE_LABELS[relationType] ?? relationType
}

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status
}

const API_BASE = '/api/v1'

export function apiUrl(path: string): string {
  return API_BASE + path
}

export async function apiRequest(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(apiUrl(path), { credentials: 'include', ...init })
}

export function csrfToken(): string {
  const part = document.cookie.split('; ').find((item) => item.startsWith('XSRF-TOKEN='))
  return part ? decodeURIComponent(part.split('=').slice(1).join('=')) : ''
}

export async function responseMessage(response: Response, fallback: string): Promise<string> {
  try {
    const body = (await response.json()) as { message?: unknown }
    if (typeof body.message === 'string' && body.message.trim()) return body.message
  } catch {
    // response body is not JSON; keep the fallback message
  }
  return fallback
}

export async function fetchJson<T>(path: string): Promise<T> {
  const response = await apiRequest(path)
  if (!response.ok) throw new Error(await responseMessage(response, '请求失败（' + response.status + '）'))
  return (await response.json()) as T
}

export async function mutate(method: 'POST' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<Response> {
  await apiRequest('/auth/csrf')
  const headers: Record<string, string> = { 'X-XSRF-TOKEN': csrfToken() }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  return apiRequest(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}
