import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { api, type AzureDevOpsConnection, type CollaboratorAzureSource } from '@/lib/api'

type Props = {
  value: CollaboratorAzureSource[]
  onChange: (sources: CollaboratorAzureSource[]) => void
}

export function CollaboratorAzureSourcesEditor({ value, onChange }: Props) {
  const [connections, setConnections] = useState<AzureDevOpsConnection[]>([])
  const [projectsByConnection, setProjectsByConnection] = useState<Record<number, string[]>>({})

  useEffect(() => {
    void api.listAzureDevOpsConnections().then(setConnections).catch(() => setConnections([]))
  }, [])

  const loadProjects = async (connectionId: number, organization: string) => {
    const names = await api.listAzureDevOpsProjects({ organization, connectionId })
    setProjectsByConnection((prev) => ({ ...prev, [connectionId]: names }))
  }

  const addLink = () => {
    const first = connections[0]
    if (!first) return
    onChange([
      ...value,
      {
        connection_id: first.id,
        team_project: first.projects[0] ?? '',
      },
    ])
  }

  const updateLink = (index: number, patch: Partial<CollaboratorAzureSource>) => {
    const next = value.map((item, i) => (i === index ? { ...item, ...patch } : item))
    onChange(next)
  }

  const removeLink = (index: number) => {
    onChange(value.filter((_, i) => i !== index))
  }

  return (
    <div className="md:col-span-2 space-y-3 rounded-md border border-line bg-paper/30 p-4">
      <div>
        <Label>Origens de apontamento (Azure DevOps)</Label>
        <p className="mt-1 text-xs text-muted">
          Defina em quais coleções e projetos as Tasks deste colaborador serão importadas.
        </p>
      </div>
      {value.length === 0 && (
        <p className="text-sm text-muted">Nenhum vínculo — a sincronização ignorará as Tasks deste colaborador.</p>
      )}
      {value.map((link, index) => {
        const connection = connections.find((c) => c.id === link.connection_id)
        const projects =
          projectsByConnection[link.connection_id] ?? connection?.projects ?? []
        return (
          <div key={index} className="grid gap-2 rounded-md border border-line/80 bg-paper p-3 md:grid-cols-3">
            <div>
              <Label className="text-xs">Coleção</Label>
              <select
                className="mt-1 w-full rounded-md border border-line bg-paper px-2 py-2 text-sm"
                value={link.connection_id}
                onChange={(e) => {
                  const connectionId = Number(e.target.value)
                  const conn = connections.find((c) => c.id === connectionId)
                  updateLink(index, {
                    connection_id: connectionId,
                    team_project: conn?.projects[0] ?? '',
                  })
                  if (conn) void loadProjects(conn.id, conn.organization)
                }}
              >
                {connections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.organization}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <Label className="text-xs">Projeto</Label>
              <select
                className="mt-1 w-full rounded-md border border-line bg-paper px-2 py-2 text-sm"
                value={link.team_project}
                onChange={(e) => updateLink(index, { team_project: e.target.value })}
              >
                {projects.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
              {connection && projects.length === 0 && (
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  className="mt-2"
                  onClick={() => void loadProjects(connection.id, connection.organization)}
                >
                  Carregar projetos
                </Button>
              )}
            </div>
            <div>
              <Label className="text-xs">Identidade Azure (opcional)</Label>
              <Input
                className="mt-1"
                placeholder="uniqueName / e-mail"
                value={link.azure_unique_name ?? ''}
                onChange={(e) =>
                  updateLink(index, { azure_unique_name: e.target.value.trim() || null })
                }
              />
            </div>
            <div className="md:col-span-3">
              <Button type="button" size="sm" variant="secondary" onClick={() => removeLink(index)}>
                Remover vínculo
              </Button>
            </div>
          </div>
        )
      })}
      <Button type="button" size="sm" variant="secondary" disabled={connections.length === 0} onClick={addLink}>
        Adicionar origem
      </Button>
    </div>
  )
}
