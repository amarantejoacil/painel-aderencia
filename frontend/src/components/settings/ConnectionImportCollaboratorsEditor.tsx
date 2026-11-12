import { useEffect, useMemo, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { api, type Collaborator, type ConnectionImportCollaborator } from '@/lib/api'
import { cn } from '@/lib/utils'

export type ImportCollaboratorDraft = {
  collaborator_id: number
  team_project: string
  azure_unique_name?: string | null
  azure_wiql_assignee?: string | null
}

export type ImportCollaboratorsDraft = {
  import_collaborator_mode: 'all_project' | 'selected'
  import_collaborators: ImportCollaboratorDraft[]
}

type Props = {
  connectionId: number | null
  projectOptions: string[]
  value: ImportCollaboratorsDraft
  onChange: (next: ImportCollaboratorsDraft) => void
  busy?: boolean
  onError?: (message: string) => void
}

export function importDraftFromConnection(
  connection: {
    import_collaborator_mode?: string
    import_collaborators?: ConnectionImportCollaborator[]
  },
): ImportCollaboratorsDraft {
  const mode =
    connection.import_collaborator_mode === 'selected' ? 'selected' : 'all_project'
  return {
    import_collaborator_mode: mode,
    import_collaborators: (connection.import_collaborators ?? []).map((c) => ({
      collaborator_id: c.collaborator_id,
      team_project: c.team_project,
      azure_unique_name: c.azure_unique_name,
      azure_wiql_assignee: c.azure_wiql_assignee,
    })),
  }
}

export function defaultImportDraftForPreset(presetId: string): ImportCollaboratorsDraft {
  return {
    import_collaborator_mode: presetId === 'dapi' ? 'selected' : 'all_project',
    import_collaborators: [],
  }
}

export function selectedImportReady(draft: ImportCollaboratorsDraft): boolean {
  if (draft.import_collaborator_mode !== 'selected') return true
  if (draft.import_collaborators.length === 0) return false
  return draft.import_collaborators.every(
    (c) => (c.azure_wiql_assignee ?? '').trim() && (c.azure_unique_name ?? '').trim(),
  )
}

export function ConnectionImportCollaboratorsEditor({
  connectionId,
  projectOptions,
  value,
  onChange,
  busy = false,
  onError,
}: Props) {
  const [collaborators, setCollaborators] = useState<Collaborator[]>([])
  const [validatingKey, setValidatingKey] = useState<string | null>(null)

  useEffect(() => {
    void api.listCollaborators().then(setCollaborators).catch(() => setCollaborators([]))
  }, [])

  const nameById = useMemo(() => {
    const map = new Map<number, string>()
    for (const c of collaborators) map.set(c.id, c.name)
    for (const link of value.import_collaborators) {
      const fromConn = collaborators.find((c) => c.id === link.collaborator_id)
      if (fromConn) map.set(link.collaborator_id, fromConn.name)
    }
    return map
  }, [collaborators, value.import_collaborators])

  const projects = projectOptions.length > 0 ? projectOptions : ['']

  const addCollaborator = (collaboratorId: number) => {
    const team_project = projects[0] ?? ''
    if (!collaboratorId || !team_project) return
    const exists = value.import_collaborators.some(
      (c) => c.collaborator_id === collaboratorId && c.team_project === team_project,
    )
    if (exists) return
    onChange({
      ...value,
      import_collaborators: [
        ...value.import_collaborators,
        { collaborator_id: collaboratorId, team_project },
      ],
    })
  }

  const updateLink = (index: number, patch: Partial<ImportCollaboratorDraft>) => {
    onChange({
      ...value,
      import_collaborators: value.import_collaborators.map((item, i) =>
        i === index ? { ...item, ...patch } : item,
      ),
    })
  }

  const removeLink = (index: number) => {
    onChange({
      ...value,
      import_collaborators: value.import_collaborators.filter((_, i) => i !== index),
    })
  }

  const validateLink = async (index: number) => {
    if (connectionId == null) {
      onError?.('Salve ou ative a coleção antes de validar a identidade Azure.')
      return
    }
    const link = value.import_collaborators[index]
    if (!link) return
    const key = `${link.collaborator_id}-${link.team_project}`
    setValidatingKey(key)
    try {
      const result = await api.validateAzureDevOpsAssignee(connectionId, {
        collaborator_id: link.collaborator_id,
        team_project: link.team_project,
      })
      updateLink(index, {
        azure_unique_name: result.unique_name,
        azure_wiql_assignee: result.wiql_literal,
      })
    } catch (err) {
      onError?.((err as Error).message)
    } finally {
      setValidatingKey(null)
    }
  }

  return (
    <div className="space-y-3 rounded-md border border-line bg-paper/40 p-4">
      <div>
        <Label>Colaboradores para importação</Label>
        <p className="mt-1 text-xs text-muted">
          No modo selecionado, a consulta WIQL no Azure filtra por responsável — não importa todas as Tasks do
          projeto.
        </p>
      </div>

      <div className="flex flex-col gap-2 sm:flex-row sm:gap-6">
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name={`import-mode-${connectionId ?? 'new'}`}
            checked={value.import_collaborator_mode === 'all_project'}
            onChange={() => onChange({ ...value, import_collaborator_mode: 'all_project' })}
          />
          Todos os colaboradores do projeto
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name={`import-mode-${connectionId ?? 'new'}`}
            checked={value.import_collaborator_mode === 'selected'}
            onChange={() => onChange({ ...value, import_collaborator_mode: 'selected' })}
          />
          Somente colaboradores selecionados
        </label>
      </div>

      {value.import_collaborator_mode === 'selected' && (
        <>
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[200px] flex-1">
              <Label className="text-xs">Adicionar colaborador</Label>
              <select
                className="mt-1 w-full rounded-md border border-line bg-paper px-2 py-2 text-sm"
                defaultValue=""
                onChange={(e) => {
                  const id = Number(e.target.value)
                  if (id) addCollaborator(id)
                  e.target.value = ''
                }}
              >
                <option value="">Selecione…</option>
                {collaborators.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {value.import_collaborators.length === 0 && (
            <p className="text-sm text-amber-900">Selecione ao menos um colaborador.</p>
          )}

          <ul className="space-y-2">
            {value.import_collaborators.map((link, index) => {
              const name = nameById.get(link.collaborator_id) ?? `Colaborador #${link.collaborator_id}`
              const validated = Boolean(link.azure_unique_name && link.azure_wiql_assignee)
              const vKey = `${link.collaborator_id}-${link.team_project}`
              return (
                <li
                  key={`${link.collaborator_id}-${link.team_project}-${index}`}
                  className="rounded-md border border-line/80 bg-paper p-3 text-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium">{name}</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-2">
                        <div>
                          <Label className="text-xs">Projeto de origem</Label>
                          <select
                            className="mt-1 w-full rounded-md border border-line bg-paper px-2 py-1.5 text-sm"
                            value={link.team_project}
                            onChange={(e) =>
                              updateLink(index, {
                                team_project: e.target.value,
                                azure_unique_name: null,
                                azure_wiql_assignee: null,
                              })
                            }
                          >
                            {projects.map((p) => (
                              <option key={p} value={p}>
                                {p}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>
                      {validated ? (
                        <p className="mt-2 text-xs text-muted">
                          Identidade Azure:{' '}
                          <span className="font-mono text-ink">{link.azure_unique_name}</span>
                          {' · '}
                          WIQL: {link.azure_wiql_assignee}
                        </p>
                      ) : (
                        <p className="mt-2 text-xs text-amber-900">Identidade Azure pendente de validação.</p>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={busy || validatingKey === vKey}
                        onClick={() => void validateLink(index)}
                      >
                        {validatingKey === vKey ? 'Validando…' : 'Validar identidade Azure'}
                      </Button>
                      <Button type="button" size="sm" variant="secondary" onClick={() => removeLink(index)}>
                        Remover
                      </Button>
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        </>
      )}

      <p
        className={cn(
          'text-xs',
          value.import_collaborator_mode === 'selected' && !selectedImportReady(value)
            ? 'text-amber-900'
            : 'text-muted',
        )}
      >
        Modo:{' '}
        <span className="font-medium text-ink">
          {value.import_collaborator_mode === 'selected' ? 'Somente selecionados' : 'Projeto completo'}
        </span>
        {value.import_collaborator_mode === 'selected' &&
          ` · ${value.import_collaborators.length} vínculo(s) · projetos: ${projects.join(', ') || '—'}`}
      </p>
    </div>
  )
}
