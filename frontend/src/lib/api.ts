export type Project = {
  id: number
  name: string
  description: string | null
  niche: string | null
  keywords: string | null
  language: string | null
  keyword_list: string[]
  created_at: string
  target_domains?: { id: number; domain: string; label: string | null }[]
}

export type Domain = {
  id: number
  project_id: number
  domain: string
  source: string
  status: "new" | "queued" | "scanning" | "scanned" | "failed" | "blocked"
  category: string | null
  niche: string | null
  saved: boolean
  opportunity_status: string
  contact_name: string | null
  contact_email: string | null
  contact_url: string | null
  publishing_requirements: string | null
  latest_score: number | null
  latest_spam_risk: "low" | "medium" | "high" | null
  opportunity_count: number
  last_scanned_at: string | null
  created_at: string
}

export type Scan = {
  id: number
  scanned_at: string
  final_url: string | null
  http_status: number | null
  https_available: boolean | null
  response_ms: number | null
  title: string | null
  meta_description: string | null
  language: string | null
  language_source: string | null
  country: string | null
  country_source: string | null
  category: string | null
  robots_txt_found: boolean | null
  robots_allows_crawl: boolean | null
  meta_noindex: boolean | null
  sitemap_found: boolean | null
  sitemap_url_count: number | null
  dns_resolves: boolean | null
  ip_addresses: string[] | null
  registration_date: string | null
  registrar: string | null
  rdap_status: string | null
  contact_emails: string[] | null
  contact_pages: string[] | null
  social_links: string[] | null
  guideline_pages: string[] | null
  internal_pages_count: number | null
  external_links_count: number | null
  pages_fetched: number
  rendered_with_browser: boolean
  blocked_reason: string | null
  error: string | null
}

export type Factor = {
  label: string
  weight: number
  value: number | null
  points: number | null
  available: boolean
  notes: string[]
}

export type Quality = {
  score: number
  spam_score: number
  spam_risk: "low" | "medium" | "high"
  factors: Record<string, Factor>
  spam_flags: string[] | null
  unavailable: string[] | null
  computed_at: string
  disclaimer: string
}

export type Opportunity = {
  id: number
  domain_id: number
  url: string
  page_title: string | null
  opportunity_type: string
  accepts_submissions: "yes" | "no" | "unclear"
  confidence: number
  verified: boolean
  paid_only: boolean
  evidence: string[] | null
  requirements: string[] | null
  contact_email: string | null
  status: string
  detected_at: string
  domain?: string
  domain_score?: number | null
  domain_spam_risk?: string | null
}

export type Note = { id: number; body: string; created_at: string }

export type History = {
  id: number
  status: string
  message: string | null
  pages_fetched: number
  duration_ms: number | null
  started_at: string
}

export type DomainDetail = Domain & {
  latest_scan: Scan | null
  quality: Quality | null
  opportunities: Opportunity[]
  notes: Note[]
  history: History[]
  score_history: { score: number; spam_risk: string; computed_at: string }[]
}

export type Paged<T> = { total: number; page: number; page_size: number; items: T[]; categories?: string[] }

export type Job = {
  id: string
  kind: string
  label: string
  status: "pending" | "running" | "done" | "failed" | "cancelled"
  total: number
  done: number
  created_at: string
  finished_at: string | null
  error: string | null
  result: unknown
  logs: string[]
}

export type Backlink = {
  id: number
  project_id: number
  source_url: string
  target_url: string
  anchor_text: string | null
  expected_rel: string
  status: string
  actual_rel: string | null
  actual_anchor: string | null
  actual_href: string | null
  last_http_status: number | null
  page_changed_at: string | null
  last_checked_at: string | null
  first_seen_at: string | null
  created_at: string
  target_domain?: string | null
}

export type BacklinkCheck = {
  id: number
  checked_at: string
  status: string
  http_status: number | null
  link_found: boolean
  rel: string | null
  anchor: string | null
  href: string | null
  page_changed: boolean
  message: string | null
}

export type Settings = {
  version: string
  bulk_scan_unlocked: boolean
  small_batch_limit: number
  user_agent: string
  per_host_delay: number
  max_concurrency: number
  max_pages_per_domain: number
  request_timeout: number
  use_playwright: boolean
  playwright_installed: boolean
  monitor_hour: number
  database: string
  providers: { name: string; requires_api_key: boolean; configured: boolean }[]
}

export type DashboardData = {
  totals: {
    discovered: number
    analyzed: number
    failed_scans: number
    qualified: number
    publishing_opportunities: number
    active_backlinks: number
    lost_backlinks: number
    backlinks_total: number
  }
  backlink_status: Record<string, number>
  opportunities_by_type: Record<string, number>
  domains_by_category: { category: string; count: number }[]
  score_distribution: { bucket: string; count: number }[]
  spam_risk: Record<string, number>
  pipeline: Record<string, number>
  scan_activity: { date: string; scans: number }[]
  top_domains: { id: number; domain: string; score: number | null; spam_risk: string | null; opportunities: number; category: string | null }[]
  projects: number
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {} }
  if (body instanceof FormData) {
    init.body = body
  } else if (body !== undefined) {
    init.body = JSON.stringify(body)
    ;(init.headers as Record<string, string>)["Content-Type"] = "application/json"
  }
  const res = await fetch(path, init)
  if (!res.ok) {
    let msg = res.statusText
    try {
      const data = await res.json()
      msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg)
  }
  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}

export function qs(params: Record<string, unknown>): string {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "" || v === "all") continue
    sp.set(k, String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ""
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b),
  patch: <T>(p: string, b?: unknown) => request<T>("PATCH", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
}
