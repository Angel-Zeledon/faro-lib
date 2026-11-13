// The MCP chapter of /desarrolladores: its data, and the snippets built from it.
//
// The tool catalogue is DATA, like the REST reference: backend/scripts/
// export_mcp_tools.py writes src/data/mcp-tools.json from the server's own
// catalogue, so this page cannot list a tool the server does not offer, and
// every count on the page is read from that file, never typed by hand. Tool
// names, titles and descriptions stay in English, the language of the code they
// document — the same treatment the REST reference gives public-api.json.
//
// The connection snippets are code, so they are English; only the steps around
// them are copy (src/i18n/developers*.ts).
import raw from '@/data/mcp-tools.json'
import type { SchemaField, SchemaNode } from '@/lib/apiSchema'
import { appHref, SITE_URL } from '@/lib/siteUrls'

export type McpGroup =
  | 'planning' | 'inventory' | 'purchase-orders' | 'suppliers' | 'data'
  | 'training' | 'forecasts' | 'reports' | 'alerts' | 'discovery'

/** The order the groups are shown in: the daily decision first, the generic
 *  doors to the whole API last. A group the export adds later is appended. */
export const MCP_GROUP_ORDER: McpGroup[] = [
  'planning', 'inventory', 'purchase-orders', 'suppliers', 'forecasts',
  'training', 'data', 'reports', 'alerts', 'discovery',
]

/** A JSON Schema as the MCP server publishes it (`inputSchema`). Loose on
 *  purpose: the converter below reads only what the tree can draw. */
export type JsonSchema = {
  type?: string | string[]
  properties?: Record<string, JsonSchema>
  required?: string[]
  items?: JsonSchema
  enum?: unknown[]
  default?: unknown
  description?: string
  format?: string
  minimum?: number
  maximum?: number
  exclusiveMinimum?: number
  minLength?: number
  maxLength?: number
  anyOf?: JsonSchema[]
  oneOf?: JsonSchema[]
  additionalProperties?: boolean | JsonSchema
}

export type McpTool = {
  name: string
  title: string
  description: string
  group: McpGroup | string
  scope: 'read' | 'write'
  read_only: boolean
  destructive: boolean
  needs_confirm: boolean
  input_schema: JsonSchema
  example_arguments: Record<string, unknown>
}

export type McpSnapshot = {
  generated_by: string
  endpoint_path: string
  protocol_versions: string[]
  counts: { tools: number; read: number; write: number; destructive: number; operations_reachable: number }
  tools: McpTool[]
}

export const MCP = raw as unknown as McpSnapshot

/** The tools by group, in MCP_GROUP_ORDER, empty groups left out. */
export function mcpGroups(): { group: string; tools: McpTool[] }[] {
  const known = new Set<string>(MCP_GROUP_ORDER)
  const extra = Array.from(new Set(MCP.tools.map(t => t.group).filter(g => !known.has(g))))
  return [...MCP_GROUP_ORDER, ...extra]
    .map(group => ({ group, tools: MCP.tools.filter(t => t.group === group) }))
    .filter(g => g.tools.length > 0)
}

/** How a tool may act, for its badge: a destructive tool is also a write. */
export function accessOf(tool: McpTool): 'read' | 'write' | 'destructive' {
  if (tool.destructive) return 'destructive'
  return tool.scope === 'write' || !tool.read_only ? 'write' : 'read'
}

/** The server's URL as an integration types it — built exactly like the REST
 *  base on this page (apiBase in DevelopersPage.tsx): absolute where the build
 *  knows the app's origin, the landing's origin otherwise. */
export function mcpUrl(): string {
  const app = appHref(MCP.endpoint_path)
  return app.startsWith('http') ? app : `${SITE_URL}${MCP.endpoint_path}`
}

/** The instance root the stdio pipe wants in STOCKAI_URL: the URL above
 *  without its path (the script appends /api/v1/mcp itself). */
export function instanceRoot(url: string): string {
  return url.endsWith(MCP.endpoint_path) ? url.slice(0, -MCP.endpoint_path.length) : url
}

// ── JSON Schema → the reference's schema tree ────────────────────────────────

function typeOf(s: JsonSchema): { type: string; nullable: boolean } {
  const t = s.type
  if (Array.isArray(t)) {
    const nonNull = t.filter(x => x !== 'null')
    return { type: nonNull.join(' | ') || 'null', nullable: nonNull.length < t.length }
  }
  if (t) return { type: t, nullable: false }
  if (s.properties) return { type: 'object', nullable: false }
  if (s.items) return { type: 'array', nullable: false }
  if (s.enum && s.enum.length > 0) return { type: typeof s.enum[0] === 'number' ? 'number' : 'string', nullable: false }
  return { type: 'any', nullable: false }
}

/** One JSON Schema as the tree the REST reference draws (SchemaTree). */
export function schemaToNode(s: JsonSchema | undefined, depth = 0): SchemaNode {
  if (!s || typeof s !== 'object' || depth > 8) return { type: 'any' }
  const branches = s.anyOf ?? s.oneOf
  if (branches && branches.length > 0) {
    const nonNull = branches.filter(b => b.type !== 'null')
    const nullable = nonNull.length < branches.length
    if (nonNull.length === 1) return { ...schemaToNode({ ...nonNull[0], description: s.description ?? nonNull[0].description }, depth), nullable }
    const nodes = nonNull.map(b => schemaToNode(b, depth + 1))
    return { type: nodes.map(n => n.type).join(' | '), any_of: nodes, nullable, description: s.description }
  }
  const { type, nullable } = typeOf(s)
  const node: SchemaNode = { type }
  if (nullable) node.nullable = true
  if (s.description) node.description = s.description
  if (s.format) node.format = s.format
  if (s.enum) node.enum = s.enum
  if (s.default !== undefined) node.default = s.default
  if (s.minimum !== undefined) node.minimum = s.minimum
  if (s.maximum !== undefined) node.maximum = s.maximum
  if (s.exclusiveMinimum !== undefined) node.exclusive_minimum = s.exclusiveMinimum
  if (s.minLength !== undefined) node.min_length = s.minLength
  if (s.maxLength !== undefined) node.max_length = s.maxLength
  if (type === 'array' && s.items) node.items = schemaToNode(s.items, depth + 1)
  if (type === 'object') {
    const props = Object.entries(s.properties ?? {})
    const required = new Set(s.required ?? [])
    if (props.length > 0) {
      node.fields = props.map(([name, p]): SchemaField => ({ ...schemaToNode(p, depth + 1), name, required: required.has(name) }))
    } else if (s.additionalProperties && typeof s.additionalProperties === 'object') {
      node.values = schemaToNode(s.additionalProperties, depth + 1)
    } else if (depth > 0) {
      node.free_form = true
    }
  }
  return node
}

/** A tool's arguments as the tree's root object. */
export function argumentsNode(tool: McpTool): SchemaNode {
  return schemaToNode({ ...tool.input_schema, type: 'object' })
}

export function hasArguments(tool: McpTool): boolean {
  return Object.keys(tool.input_schema.properties ?? {}).length > 0
}

/** The JSON-RPC request a client sends to run the tool. */
export function exampleCall(tool: McpTool, id = 1): string {
  return JSON.stringify(
    { jsonrpc: '2.0', id, method: 'tools/call', params: { name: tool.name, arguments: tool.example_arguments ?? {} } },
    null,
    2,
  )
}

// ── Connection snippets, one per client ──────────────────────────────────────

export type McpClientId = 'claude' | 'chatgpt' | 'claude-code' | 'cursor' | 'vscode' | 'other'
export const MCP_CLIENTS: McpClientId[] = ['claude', 'chatgpt', 'claude-code', 'cursor', 'vscode', 'other']

export type Snippet = { id: string; title: string; code: string; lang: 'bash' | 'json' | 'clike' }

/** What each client's guide shows under its steps. Every snippet names the
 *  same URL; none carries a real key (`sk_live_…` or an environment variable). */
export function snippetsFor(client: McpClientId, url: string): Snippet[] {
  switch (client) {
    case 'claude':
    case 'chatgpt':
      return [{ id: 'url', title: 'URL', code: url, lang: 'clike' }]
    case 'claude-code':
      return [
        {
          id: 'oauth',
          title: 'shell · OAuth',
          code: `claude mcp add --transport http stockai ${url}\n\n# then, inside Claude Code, sign in:\n/mcp`,
          lang: 'bash',
        },
        {
          id: 'key',
          title: 'shell · API key',
          code: `claude mcp add --transport http stockai ${url} \\\n  --header "Authorization: Bearer sk_live_…"`,
          lang: 'bash',
        },
      ]
    case 'cursor':
      return [{
        id: 'json',
        title: '~/.cursor/mcp.json',
        code: JSON.stringify({
          mcpServers: {
            stockai: {
              url,
              headers: { Authorization: 'Bearer ${env:STOCKAI_API_KEY}' },
            },
          },
        }, null, 2),
        lang: 'json',
      }]
    case 'vscode':
      return [{
        id: 'json',
        title: '.vscode/mcp.json',
        code: JSON.stringify({
          inputs: [
            { type: 'promptString', id: 'stockai-key', description: 'StockAI API key (sk_live_…)', password: true },
          ],
          servers: {
            stockai: {
              type: 'http',
              url,
              headers: { Authorization: 'Bearer ${input:stockai-key}' },
            },
          },
        }, null, 2),
        lang: 'json',
      }]
    case 'other':
      return [
        {
          id: 'http',
          title: 'Streamable HTTP',
          code: `URL        ${url}\nTransport  Streamable HTTP (POST, JSON-RPC 2.0)\nAuth       OAuth 2.1 (sign in to StockAI)\n           or  Authorization: Bearer sk_live_…`,
          lang: 'clike',
        },
        {
          id: 'stdio',
          title: 'stdio · mcp_server/stockai_mcp.py',
          code: JSON.stringify({
            mcpServers: {
              stockai: {
                command: 'python',
                args: ['/absolute/path/to/stockai_mcp.py'],
                env: { STOCKAI_URL: instanceRoot(url), STOCKAI_API_KEY: 'sk_live_…' },
              },
            },
          }, null, 2),
          lang: 'json',
        },
        {
          id: 'curl',
          title: 'shell · tools/list',
          code: `curl ${url} \\\n  -H "Authorization: Bearer sk_live_…" \\\n  -H "Content-Type: application/json" \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'`,
          lang: 'bash',
        },
      ]
  }
}
