import {
  createContext,
  startTransition,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

export type Part = {
  id: string
  name: string
  material: string
  thickness: number
  description: string
  quantity: number
  dxf_file_name: string
  dxf_download_url: string
  svg_preview_url: string | null
  area: number | null
  width: number | null
  height: number | null
  created_at: string
  updated_at: string
}

export type Sheet = {
  id: string
  name: string
  material: string
  thickness: number
  width: number
  height: number
  cost: number
  created_at: string
  updated_at: string
}

export type JobPlacement = {
  part_id: string
  part_name: string
  instance_index: number
  rotation_deg: number
  x: number
  y: number
  width: number
  height: number
  area: number
  part_cost: number
}

export type JobMetrics = {
  sheet_area: number
  used_area: number
  waste_area: number
  used_percent: number
  waste_percent: number
  sheet_cost: number
  used_cost: number
  waste_cost: number
}

export type Job = {
  id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  message: string | null
  progress_percent: number
  progress_current: number
  progress_total: number
  sheet_id: string
  created_at: string
  started_at: string | null
  finished_at: string | null
  metrics: JobMetrics | null
  placements: JobPlacement[]
  preview_url: string | null
  dxf_output_url: string | null
  error_text: string | null
}

type PartDraft = {
  name: string
  material: string
  thickness: number
  quantity: number
  description: string
  file: File | null
}

type SheetDraft = {
  name: string
  material: string
  thickness: number
  width: number
  height: number
  cost: number
}

type AppContextValue = {
  parts: Part[]
  sheets: Sheet[]
  jobs: Job[]
  loading: boolean
  error: string | null
  setError: (value: string | null) => void
  refreshAll: () => Promise<void>
  createPart: (draft: PartDraft) => Promise<Part>
  createSheet: (draft: SheetDraft) => Promise<Sheet>
  createJob: (sheetId: string, items: Array<{ partId: string; quantity: number }>) => Promise<Job>
  deletePart: (partId: string) => Promise<void>
  deleteSheet: (sheetId: string) => Promise<void>
}

const AppContext = createContext<AppContextValue | null>(null)

async function api<T>(input: string, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init)
  if (!response.ok) {
    let message = 'Poziadavka zlyhala.'
    try {
      const payload = await response.json()
      message = payload.detail ?? message
    } catch {
      message = response.statusText || message
    }
    throw new Error(message)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return response.json() as Promise<T>
}

export function formatMoney(value: number | null | undefined): string {
  if (value == null) return '-'
  return new Intl.NumberFormat('sk-SK', {
    style: 'currency',
    currency: 'EUR',
    maximumFractionDigits: 2,
  }).format(value)
}

export function formatDate(value: string | null): string {
  if (!value) return '-'
  return new Intl.DateTimeFormat('sk-SK', {
    dateStyle: 'short',
    timeStyle: 'short',
  }).format(new Date(value))
}

export function statusLabel(status: Job['status']): string {
  if (status === 'queued') return 'V rade'
  if (status === 'running') return 'Prebieha'
  if (status === 'completed') return 'Hotovo'
  return 'Chyba'
}

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [parts, setParts] = useState<Part[]>([])
  const [sheets, setSheets] = useState<Sheet[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  async function refreshAll() {
    setError(null)
    setLoading(true)
    try {
      const [partsData, sheetsData, jobsData] = await Promise.all([
        api<Part[]>('/api/parts'),
        api<Sheet[]>('/api/sheets'),
        api<Job[]>('/api/jobs'),
      ])
      startTransition(() => {
        setParts(partsData)
        setSheets(sheetsData)
        setJobs(jobsData)
      })
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Nepodarilo sa nacitat data.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refreshAll()
  }, [])

  useEffect(() => {
    const activeJobs = jobs.filter((job) => job.status === 'queued' || job.status === 'running')
    if (!activeJobs.length) {
      return undefined
    }
    const timer = window.setInterval(async () => {
      try {
        const refreshed = await Promise.all(activeJobs.map((job) => api<Job>(`/api/jobs/${job.id}`)))
        startTransition(() => {
          setJobs((current) =>
            current.map((job) => refreshed.find((next) => next.id === job.id) ?? job),
          )
        })
      } catch {
        window.clearInterval(timer)
      }
    }, 2000)
    return () => window.clearInterval(timer)
  }, [jobs])

  async function createPart(draft: PartDraft) {
    if (!draft.file) {
      throw new Error('Vyberte DXF subor.')
    }
    const payload = new FormData()
    payload.append('name', draft.name)
    payload.append('material', draft.material)
    payload.append('thickness', String(draft.thickness))
    payload.append('quantity', String(draft.quantity))
    payload.append('description', draft.description)
    payload.append('dxf_file', draft.file)
    const created = await api<Part>('/api/parts', { method: 'POST', body: payload })
    setParts((current) => [created, ...current])
    return created
  }

  async function createSheet(draft: SheetDraft) {
    const created = await api<Sheet>('/api/sheets', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(draft),
    })
    setSheets((current) => [created, ...current])
    return created
  }

  async function createJob(sheetId: string, items: Array<{ partId: string; quantity: number }>) {
    const created = await api<Job>('/api/jobs/nest', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        sheet_id: sheetId,
        items: items.map((item) => ({ part_id: item.partId, quantity: item.quantity })),
      }),
    })
    setJobs((current) => [created, ...current])
    return created
  }

  async function deletePart(partId: string) {
    await api<void>(`/api/parts/${partId}`, { method: 'DELETE' })
    setParts((current) => current.filter((part) => part.id !== partId))
  }

  async function deleteSheet(sheetId: string) {
    await api<void>(`/api/sheets/${sheetId}`, { method: 'DELETE' })
    setSheets((current) => current.filter((sheet) => sheet.id !== sheetId))
  }

  const value = useMemo<AppContextValue>(
    () => ({
      parts,
      sheets,
      jobs,
      loading,
      error,
      setError,
      refreshAll,
      createPart,
      createSheet,
      createJob,
      deletePart,
      deleteSheet,
    }),
    [parts, sheets, jobs, loading, error],
  )

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export function useAppState() {
  const context = useContext(AppContext)
  if (!context) {
    throw new Error('useAppState must be used inside AppStateProvider.')
  }
  return context
}
