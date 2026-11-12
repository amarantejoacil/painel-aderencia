import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { api, type AzureDevOpsConnection, type AzureDevOpsSettings } from '@/lib/api'
import { formatDate, formatDateTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import {
  AzureCollectionPresetFields,
  DepartmentIdentityBanner,
} from '@/components/settings/AzureCollectionPresetFields'
import {
  ConnectionImportCollaboratorsEditor,
  defaultImportDraftForPreset,
  importDraftFromConnection,
  selectedImportReady,
  type ImportCollaboratorsDraft,
} from '@/components/settings/ConnectionImportCollaboratorsEditor'
import {
  connectionForPreset,
  defaultProjectsForPreset,
  findPresetByOrganization,
  TJMT_AZURE_COLLECTION_PRESETS,
  type AzureCollectionPreset,
  type RecommendedProject,
} from '@/lib/azureDevOpsCollectionPresets'

type ConnectionDraft = {
  base_url: string
  organization: string
  projects: string[]
  sync_enabled: boolean
}

const EMPTY_DRAFT: ConnectionDraft = {
  base_url: 'https://azure-devops.tjmt.jus.br',
  organization: '',
  projects: [],
  sync_enabled: true,
}

export function AzureDevOpsConnectionsSection() {
  const [settings, setSettings] = useState<AzureDevOpsSettings | null>(null)
  const [connections, setConnections] = useState<AzureDevOpsConnection[]>([])
  const [activeDepartmentId, setActiveDepartmentId] = useState<string>('nucleoia')
  const [pat, setPat] = useState('')
  const [patExpiresAt, setPatExpiresAt] = useState('')
  const [editingPat, setEditingPat] = useState(false)
  const [showPat, setShowPat] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)
  const [addingOther, setAddingOther] = useState(false)
  const [otherDraft, setOtherDraft] = useState<ConnectionDraft>(EMPTY_DRAFT)
  const [remoteByConnection, setRemoteByConnection] = useState<Record<number, string[]>>({})
  const [remoteNewDept, setRemoteNewDept] = useState<string[]>([])
  const [manualProject, setManualProject] = useState<Partial<Record<number | 'new' | 'other', string>>>({})
  const [testMessages, setTestMessages] = useState<Record<number, { ok: boolean; message: string }>>({})

  const activePreset = useMemo(
    () => TJMT_AZURE_COLLECTION_PRESETS.find((p) => p.id === activeDepartmentId) ?? TJMT_AZURE_COLLECTION_PRESETS[0],
    [activeDepartmentId],
  )

  const activeConnection = useMemo(
    () => connectionForPreset(connections, activePreset),
    [connections, activePreset],
  )

  const otherConnections = useMemo(
    () =>
      connections.filter(
        (c) =>
          !TJMT_AZURE_COLLECTION_PRESETS.some(
            (p) => p.organization.toLowerCase() === c.organization.toLowerCase(),
          ),
      ),
    [connections],
  )

  const [newDeptDraft, setNewDeptDraft] = useState<ConnectionDraft>(() => draftFromPreset(activePreset))
  const [newDeptImport, setNewDeptImport] = useState<ImportCollaboratorsDraft>(() =>
    defaultImportDraftForPreset(activePreset.id),
  )

  useEffect(() => {
    setNewDeptDraft(draftFromPreset(activePreset))
    setNewDeptImport(defaultImportDraftForPreset(activePreset.id))
    setRemoteNewDept([])
  }, [activePreset.id])

  useEffect(() => {
    if (activePreset.id !== 'dapi') return
    void api.listCollaborators().then((rows) => {
      const ivan = rows.find((c) => c.name.toLowerCase().includes('ivan figueiredo'))
      if (!ivan) return
      const project =
        newDeptDraft.projects[0] ??
        activePreset.recommended_projects.find((p) => p.defaultSelected)?.name ??
        ''
      if (!project) return
      setNewDeptImport((prev) => {
        if (prev.import_collaborators.some((l) => l.collaborator_id === ivan.id)) return prev
        return {
          ...prev,
          import_collaborator_mode: 'selected',
          import_collaborators: [...prev.import_collaborators, { collaborator_id: ivan.id, team_project: project }],
        }
      })
    })
  }, [activePreset.id, newDeptDraft.projects])

  const load = async () => {
    setError(null)
    try {
      const [settingsData, connectionRows] = await Promise.all([
        api.getAzureDevOpsSettings(),
        api.listAzureDevOpsConnections(),
      ])
      setSettings(settingsData)
      setConnections(connectionRows)
      setPatExpiresAt(settingsData.pat_expires_at ?? '')
      setEditingPat(!settingsData.pat_configured)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  useEffect(() => {
    void load()
  }, [])

  const saveCredentials = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setSaveMessage(null)
    try {
      const updated = await api.updateAzureDevOpsCredentials({
        pat: pat.trim() ? pat.trim() : null,
        pat_expires_at: patExpiresAt || null,
      })
      setSettings(updated)
      setPat('')
      setEditingPat(false)
      setSaveMessage('Credencial global salva.')
      await load()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const toggleProject = (name: string, current: string[]) => {
    const selected = new Set(current)
    if (selected.has(name)) selected.delete(name)
    else selected.add(name)
    return [...selected]
  }

  const loadProjects = async (connectionId: number, organization: string) => {
    setBusy(true)
    try {
      const names = await api.listAzureDevOpsProjects({ organization, connectionId })
      setRemoteByConnection((prev) => ({ ...prev, [connectionId]: names }))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const loadProjectsForPreset = async (preset: AzureCollectionPreset) => {
    setBusy(true)
    try {
      const names = await api.listAzureDevOpsProjects({ organization: preset.organization })
      setRemoteNewDept(names)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const persistImportCollaborators = async (connectionId: number, importDraft: ImportCollaboratorsDraft) => {
    await api.putAzureDevOpsImportCollaborators(connectionId, {
      import_collaborator_mode: importDraft.import_collaborator_mode,
      collaborators: importDraft.import_collaborators.map((c) => ({
        collaborator_id: c.collaborator_id,
        team_project: c.team_project,
        azure_unique_name: c.azure_unique_name ?? null,
        azure_wiql_assignee: c.azure_wiql_assignee ?? null,
      })),
    })
  }

  const saveConnection = async (
    connection: AzureDevOpsConnection,
    draft: ConnectionDraft,
    importDraft: ImportCollaboratorsDraft,
  ) => {
    if (draft.projects.length === 0) {
      setError('Selecione ao menos um projeto.')
      return
    }
    if (!selectedImportReady(importDraft)) {
      setError('Valide a identidade Azure de todos os colaboradores selecionados antes de salvar.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await api.updateAzureDevOpsConnection(connection.id, {
        base_url: draft.base_url.trim(),
        organization: draft.organization.trim(),
        projects: draft.projects,
        sync_enabled: draft.sync_enabled,
        import_collaborator_mode: importDraft.import_collaborator_mode,
      })
      await persistImportCollaborators(connection.id, importDraft)
      await load()
      setSaveMessage(`${connection.organization} atualizado.`)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const createFromDraft = async (
    draft: ConnectionDraft,
    importDraft: ImportCollaboratorsDraft,
    successMessage: string,
  ) => {
    if (draft.projects.length === 0) {
      setError('Selecione ao menos um projeto.')
      return
    }
    if (
      importDraft.import_collaborator_mode === 'selected' &&
      importDraft.import_collaborators.length === 0
    ) {
      setError('No modo «somente selecionados», adicione ao menos um colaborador.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const created = await api.createAzureDevOpsConnection({
        base_url: draft.base_url.trim(),
        organization: draft.organization.trim(),
        projects: draft.projects,
        sync_enabled: draft.sync_enabled,
        import_collaborator_mode: importDraft.import_collaborator_mode,
      })
      await persistImportCollaborators(created.id, importDraft)
      setAddingOther(false)
      setOtherDraft(EMPTY_DRAFT)
      await load()
      const needsValidation =
        importDraft.import_collaborator_mode === 'selected' && !selectedImportReady(importDraft)
      setSaveMessage(
        needsValidation
          ? `${successMessage} Valide a identidade Azure de cada colaborador antes de sincronizar.`
          : successMessage,
      )
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const testConnection = async (connectionId: number) => {
    setBusy(true)
    try {
      const result = await api.testAzureDevOpsConnectionById(connectionId)
      setTestMessages((prev) => ({
        ...prev,
        [connectionId]: {
          ok: result.ok,
          message: result.message ?? (result.ok ? 'Conexão ok' : 'Falha na conexão'),
        },
      }))
      await load()
    } catch (err) {
      setTestMessages((prev) => ({
        ...prev,
        [connectionId]: { ok: false, message: (err as Error).message },
      }))
    } finally {
      setBusy(false)
    }
  }

  const patConfigured = settings?.pat_configured ?? false

  return (
    <div className="space-y-6">
      <Card className="p-5">
        <h3 className="text-lg font-semibold">Credencial global (PAT)</h3>
        <p className="mt-1 text-sm text-muted">
          Um PAT com acesso às coleções <strong className="font-medium text-ink">NucleoIA</strong> e{' '}
          <strong className="font-medium text-ink">DAPI</strong>.
        </p>
        <form className="mt-4 space-y-4" onSubmit={saveCredentials}>
          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <Label htmlFor="global_pat">Personal Access Token</Label>
              {patConfigured && !editingPat && (
                <Button type="button" size="sm" variant="secondary" onClick={() => setEditingPat(true)}>
                  Alterar PAT
                </Button>
              )}
            </div>
            {patConfigured && !editingPat ? (
              <Input id="global_pat" value="••••••••••••••••" readOnly disabled />
            ) : (
              <div className="relative max-w-xl">
                <Input
                  id="global_pat"
                  type={showPat ? 'text' : 'password'}
                  value={pat}
                  placeholder={patConfigured ? 'Informe o novo PAT' : 'Cole o PAT aqui'}
                  onChange={(e) => setPat(e.target.value)}
                  autoComplete="new-password"
                  required={!patConfigured}
                />
                <button
                  type="button"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted hover:text-ink"
                  onClick={() => setShowPat((v) => !v)}
                >
                  {showPat ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            )}
          </div>
          <div className="md:w-1/2">
            <Label htmlFor="pat_expires">Expiração do PAT</Label>
            <Input
              id="pat_expires"
              type="date"
              value={patExpiresAt}
              onChange={(e) => setPatExpiresAt(e.target.value)}
            />
            {settings?.pat_expires_at && patConfigured && (
              <p className="mt-1 text-xs text-muted">Expira em: {formatDate(settings.pat_expires_at)}</p>
            )}
          </div>
          <Button type="submit" disabled={busy}>
            Salvar credencial
          </Button>
        </form>
      </Card>

      <div>
        <h3 className="text-lg font-semibold">Integrações por departamento</h3>
        <p className="mt-1 text-sm text-muted">
          Cada aba configura uma coleção Azure distinta. Aderência importa Tasks conforme os projetos e os vínculos
          dos colaboradores.
        </p>

        <div
          className="mt-4 flex flex-wrap gap-2 border-b border-line pb-2"
          role="tablist"
          aria-label="Departamentos Azure DevOps"
        >
          {TJMT_AZURE_COLLECTION_PRESETS.map((preset) => {
            const conn = connectionForPreset(connections, preset)
            const selected = activeDepartmentId === preset.id
            return (
              <button
                key={preset.id}
                type="button"
                role="tab"
                aria-selected={selected}
                className={cn(
                  'rounded-t-md px-4 py-2.5 text-left text-sm transition-colors',
                  selected
                    ? 'bg-paper font-semibold text-accent shadow-sm ring-1 ring-line'
                    : 'text-muted hover:bg-paper/60 hover:text-ink',
                )}
                onClick={() => setActiveDepartmentId(preset.id)}
              >
                <span className="block">{preset.department}</span>
                <span className="block text-xs font-normal text-muted">
                  {preset.organization}
                  {conn ? ' · configurado' : ' · pendente'}
                </span>
              </button>
            )
          })}
        </div>

        <div className="mt-4" role="tabpanel">
          {activeConnection ? (
            <ConnectionCard
              preset={activePreset}
              connection={activeConnection}
              remote={remoteByConnection[activeConnection.id] ?? []}
              testMessage={testMessages[activeConnection.id]}
              busy={busy}
              onLoadProjects={() => void loadProjects(activeConnection.id, activeConnection.organization)}
              onTest={() => void testConnection(activeConnection.id)}
              onSave={(draft, importDraft) => void saveConnection(activeConnection, draft, importDraft)}
            />
          ) : (
            <Card className="border-dashed p-5">
              <DepartmentIdentityBanner preset={activePreset} />
              <form
                className="mt-4 space-y-4"
                onSubmit={(e) => {
                  e.preventDefault()
                  void createFromDraft(
                    newDeptDraft,
                    newDeptImport,
                    `${activePreset.department} configurado.`,
                  )
                }}
              >
                <ConnectionProjectsEditor
                  connectionKey="new"
                  organization={activePreset.organization}
                  recommendedProjects={activePreset.recommended_projects}
                  projects={newDeptDraft.projects}
                  remote={remoteNewDept}
                  manual={manualProject.new ?? ''}
                  onManualChange={(value) => setManualProject((p) => ({ ...p, new: value }))}
                  onToggle={(name) =>
                    setNewDeptDraft((d) => ({ ...d, projects: toggleProject(name, d.projects) }))
                  }
                  onAddManual={() => {
                    const label = (manualProject.new ?? '').trim()
                    if (!label) return
                    setNewDeptDraft((d) =>
                      d.projects.some((p) => p.toLowerCase() === label.toLowerCase())
                        ? d
                        : { ...d, projects: [...d.projects, label] },
                    )
                    setManualProject((p) => ({ ...p, new: '' }))
                  }}
                  onLoadRemote={() => void loadProjectsForPreset(activePreset)}
                  busy={busy}
                />
                <ConnectionImportCollaboratorsEditor
                  connectionId={null}
                  projectOptions={newDeptDraft.projects}
                  value={newDeptImport}
                  onChange={setNewDeptImport}
                  busy={busy}
                  onError={setError}
                />
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={newDeptDraft.sync_enabled}
                    onChange={(e) => setNewDeptDraft({ ...newDeptDraft, sync_enabled: e.target.checked })}
                  />
                  Incluir {activePreset.department} na sincronização de aderência
                </label>
                <Button type="submit" disabled={busy}>
                  Ativar {activePreset.department}
                </Button>
              </form>
            </Card>
          )}
        </div>
      </div>

      {otherConnections.length > 0 || addingOther ? (
        <div className="space-y-3 border-t border-line pt-6">
          <h4 className="text-sm font-semibold text-muted">Outras coleções</h4>
          {otherConnections.map((connection) => (
            <ConnectionCard
              key={connection.id}
              connection={connection}
              remote={remoteByConnection[connection.id] ?? []}
              testMessage={testMessages[connection.id]}
              busy={busy}
              onLoadProjects={() => void loadProjects(connection.id, connection.organization)}
              onTest={() => void testConnection(connection.id)}
              onSave={(draft, importDraft) => void saveConnection(connection, draft, importDraft)}
            />
          ))}
          {addingOther && (
            <Card className="border-dashed p-5">
              <form
                className="space-y-3"
                onSubmit={(e) => {
                  e.preventDefault()
                  void createFromDraft(otherDraft, defaultImportDraftForPreset(''), 'Coleção adicionada.')
                }}
              >
                <AzureCollectionPresetFields
                  baseUrl={otherDraft.base_url}
                  organization={otherDraft.organization}
                  onChange={({ base_url, organization }) =>
                    setOtherDraft((d) => ({ ...d, base_url, organization }))
                  }
                />
                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <Label>URL do servidor</Label>
                    <Input
                      value={otherDraft.base_url}
                      onChange={(e) => setOtherDraft({ ...otherDraft, base_url: e.target.value })}
                      required
                    />
                  </div>
                  <div>
                    <Label>Coleção</Label>
                    <Input
                      value={otherDraft.organization}
                      onChange={(e) => setOtherDraft({ ...otherDraft, organization: e.target.value })}
                      required
                    />
                  </div>
                </div>
                <Button type="submit" disabled={busy}>
                  Criar coleção
                </Button>
                <Button type="button" variant="secondary" onClick={() => setAddingOther(false)}>
                  Cancelar
                </Button>
              </form>
            </Card>
          )}
          {!addingOther && (
            <Button type="button" size="sm" variant="secondary" onClick={() => setAddingOther(true)}>
              Adicionar outra coleção Azure
            </Button>
          )}
        </div>
      ) : null}

      {error && <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p>}
      {saveMessage && (
        <p className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-900">{saveMessage}</p>
      )}
    </div>
  )
}

function draftFromPreset(preset: AzureCollectionPreset): ConnectionDraft {
  return {
    base_url: preset.base_url,
    organization: preset.organization,
    projects: defaultProjectsForPreset(preset),
    sync_enabled: true,
  }
}

function ConnectionProjectsEditor({
  connectionKey,
  organization,
  recommendedProjects = [],
  projects,
  remote,
  manual,
  onManualChange,
  onToggle,
  onAddManual,
  onLoadRemote,
  busy,
}: {
  connectionKey: number | 'new' | 'other'
  organization: string
  recommendedProjects?: RecommendedProject[]
  projects: string[]
  remote: string[]
  manual: string
  onManualChange: (value: string) => void
  onToggle: (name: string) => void
  onAddManual: () => void
  onLoadRemote: () => void
  busy: boolean
}) {
  const recommendedNames = new Set(recommendedProjects.map((r) => r.name))
  const remoteOnly = remote.filter((name) => !recommendedNames.has(name))
  const selectedRecommended =
    projects.find((p) => recommendedNames.has(p)) ?? recommendedProjects.find((r) => r.defaultSelected)?.name ?? ''

  return (
    <div className="rounded-md border border-line bg-paper/40 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label>Projetos sincronizados em {organization || '…'}</Label>
        <Button type="button" size="sm" variant="secondary" disabled={busy || !organization.trim()} onClick={onLoadRemote}>
          Carregar projetos do Azure
        </Button>
      </div>
      {recommendedProjects.length > 0 && (
        <div className="mt-3 space-y-3 rounded-md border border-accent/20 bg-accent-soft/30 p-3">
          <div>
            <Label className="text-xs font-normal text-muted">Selecionar quadro / projeto</Label>
            <select
              className="mt-1 w-full max-w-xl rounded-md border border-line bg-paper px-3 py-2 text-sm"
              value={selectedRecommended}
              onChange={(e) => {
                const name = e.target.value
                if (!name || projects.includes(name)) return
                onToggle(name)
              }}
            >
              <option value="">Escolha na lista…</option>
              {recommendedProjects.map((r) => (
                <option key={r.name} value={r.name}>
                  {r.name}
                </option>
              ))}
            </select>
          </div>
          <div className="grid gap-2">
            {recommendedProjects.map((r) => (
              <label key={r.name} className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={projects.includes(r.name)}
                  onChange={() => onToggle(r.name)}
                />
                <span>
                  <span className="font-medium">{r.name}</span>
                  {r.hint ? <span className="mt-0.5 block text-xs text-muted">{r.hint}</span> : null}
                </span>
              </label>
            ))}
          </div>
        </div>
      )}
      {remoteOnly.length > 0 && (
        <div className="mt-3 grid max-h-52 gap-2 overflow-y-auto sm:grid-cols-2">
          {remoteOnly.map((name) => (
            <label key={`${connectionKey}-${name}`} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={projects.includes(name)} onChange={() => onToggle(name)} />
              {name}
            </label>
          ))}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <Input
          value={manual}
          placeholder="Adicionar projeto manualmente"
          onChange={(e) => onManualChange(e.target.value)}
          className="max-w-sm"
        />
        <Button type="button" variant="secondary" onClick={onAddManual}>
          Adicionar
        </Button>
      </div>
      {projects.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {projects.map((name) => (
            <button
              key={name}
              type="button"
              className="rounded-full bg-accent-soft px-3 py-1 text-xs font-medium text-accent"
              onClick={() => onToggle(name)}
            >
              {name} ×
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function ConnectionCard({
  preset,
  connection,
  remote,
  testMessage,
  busy,
  onLoadProjects,
  onTest,
  onSave,
}: {
  preset?: AzureCollectionPreset
  connection: AzureDevOpsConnection
  remote: string[]
  testMessage?: { ok: boolean; message: string }
  busy: boolean
  onLoadProjects: () => void
  onTest: () => void
  onSave: (draft: ConnectionDraft, importDraft: ImportCollaboratorsDraft) => void
}) {
  const resolvedPreset = preset ?? findPresetByOrganization(connection.organization)

  const [draft, setDraft] = useState<ConnectionDraft>({
    base_url: connection.base_url,
    organization: connection.organization,
    projects: connection.projects,
    sync_enabled: connection.sync_enabled,
  })
  const [importDraft, setImportDraft] = useState<ImportCollaboratorsDraft>(() =>
    importDraftFromConnection(connection),
  )
  const [importError, setImportError] = useState<string | null>(null)
  const [manual, setManual] = useState('')

  useEffect(() => {
    setDraft({
      base_url: connection.base_url,
      organization: connection.organization,
      projects: connection.projects,
      sync_enabled: connection.sync_enabled,
    })
    setImportDraft(importDraftFromConnection(connection))
  }, [connection])

  return (
    <Card className="overflow-hidden p-0">
      {resolvedPreset ? (
        <div className="p-5 pb-0">
          <DepartmentIdentityBanner preset={resolvedPreset} />
        </div>
      ) : (
        <div className="border-b border-line bg-paper/50 px-5 py-4">
          <h4 className="text-lg font-semibold">{connection.organization}</h4>
          <p className="text-sm text-muted font-mono">
            {connection.base_url}/{connection.organization}
          </p>
        </div>
      )}

      <div className="space-y-4 p-5">
        <div className="flex flex-wrap gap-2 text-xs">
          {connection.is_primary && (
            <span className="rounded-full bg-accent-soft px-2 py-0.5 font-medium text-accent">
              Primária (projetos)
            </span>
          )}
          <span
            className={cn(
              'rounded-full px-2 py-0.5 font-medium',
              connection.sync_enabled ? 'bg-emerald-50 text-emerald-800' : 'bg-muted/20 text-muted',
            )}
          >
            {connection.sync_enabled ? 'Sync aderência ativa' : 'Sync pausada'}
          </span>
          <span
            className={cn(
              'rounded-full px-2 py-0.5 font-medium',
              connection.configured ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-900',
            )}
          >
            {connection.configured ? 'Conexão ok' : 'Incompleta'}
          </span>
        </div>
        {connection.last_test_at && (
          <p className="text-xs text-muted">
            Último teste: {formatDateTime(connection.last_test_at)}
            {connection.last_test_ok === false ? ' · falhou' : connection.last_test_ok ? ' · ok' : ''}
          </p>
        )}

        {!resolvedPreset && (
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <Label>URL do servidor</Label>
              <Input value={draft.base_url} onChange={(e) => setDraft({ ...draft, base_url: e.target.value })} />
            </div>
            <div>
              <Label>Coleção</Label>
              <Input
                value={draft.organization}
                onChange={(e) => setDraft({ ...draft, organization: e.target.value })}
              />
            </div>
          </div>
        )}

        <ConnectionProjectsEditor
          connectionKey={connection.id}
          organization={draft.organization}
          recommendedProjects={resolvedPreset?.recommended_projects ?? []}
          projects={draft.projects}
          remote={remote}
          manual={manual}
          onManualChange={setManual}
          onToggle={(name) =>
            setDraft((d) => ({
              ...d,
              projects: d.projects.includes(name)
                ? d.projects.filter((p) => p !== name)
                : [...d.projects, name],
            }))
          }
          onAddManual={() => {
            const label = manual.trim()
            if (!label) return
            setDraft((d) =>
              d.projects.some((p) => p.toLowerCase() === label.toLowerCase())
                ? d
                : { ...d, projects: [...d.projects, label] },
            )
            setManual('')
          }}
          onLoadRemote={onLoadProjects}
          busy={busy}
        />

        <ConnectionImportCollaboratorsEditor
          connectionId={connection.id}
          projectOptions={draft.projects}
          value={importDraft}
          onChange={(next) => {
            setImportDraft(next)
            setImportError(null)
          }}
          busy={busy}
          onError={setImportError}
        />
        {importError && (
          <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900">{importError}</p>
        )}

        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.sync_enabled}
            onChange={(e) => setDraft({ ...draft, sync_enabled: e.target.checked })}
          />
          Incluir esta coleção na sincronização de aderência
        </label>

        {testMessage && (
          <p
            className={cn(
              'rounded-md px-3 py-2 text-sm',
              testMessage.ok ? 'bg-emerald-50 text-emerald-900' : 'bg-red-50 text-red-900',
            )}
          >
            {testMessage.message}
          </p>
        )}

        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="secondary" disabled={busy} onClick={onTest}>
            Testar conexão
          </Button>
          <Button
            type="button"
            disabled={busy || !selectedImportReady(importDraft)}
            onClick={() => onSave(draft, importDraft)}
          >
            Salvar {resolvedPreset?.department ?? connection.organization}
          </Button>
        </div>
      </div>
    </Card>
  )
}
