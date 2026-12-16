export const OPP_TYPE_LABEL: Record<string, string> = {
  guest_post: "Guest post",
  editorial: "Editorial contribution",
  resource_page: "Resource page",
  directory: "Business directory",
  community: "Community submission",
  partnership: "Partnership",
  unknown: "Unknown",
}

export const PIPELINE_LABEL: Record<string, string> = {
  none: "Not set",
  prospect: "Prospect",
  contacted: "Contacted",
  negotiating: "In discussion",
  accepted: "Accepted",
  published: "Published",
  rejected: "Rejected",
  not_suitable: "Not suitable",
}

export const OPP_STATUS_LABEL: Record<string, string> = {
  new: "New",
  saved: "Saved",
  contacted: "Contacted",
  submitted: "Submitted",
  published: "Published",
  rejected: "Rejected",
  ignored: "Ignored",
}

export const BACKLINK_STATUS_LABEL: Record<string, string> = {
  pending: "Not checked yet",
  active: "Active",
  missing: "Link removed",
  wrong_target: "Wrong destination",
  rel_changed: "Attribute changed",
  unreachable: "Page unreachable",
  blocked: "Blocked by site",
}

export function fmtDate(iso: string | null | undefined, withTime = false): string {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return withTime
    ? d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
    : d.toLocaleDateString(undefined, { dateStyle: "medium" })
}

export function fmtNum(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : n.toLocaleString()
}

export function hostOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "")
  } catch {
    return url
  }
}
