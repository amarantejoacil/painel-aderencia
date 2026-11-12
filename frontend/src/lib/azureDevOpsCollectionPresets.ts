export type RecommendedProject = {
  /** Nome oficial do Team Project no Azure DevOps. */
  name: string
  hint?: string
  defaultSelected?: boolean
}

export type AzureCollectionPreset = {
  id: string
  /** Nome do departamento / unidade (ex.: NIA Hub, DAPI). */
  department: string
  label: string
  description: string
  base_url: string
  organization: string
  collection_url: string
  recommended_projects: RecommendedProject[]
}

/** Coleções Azure DevOps Server do TJMT usadas pelo contrato NIA. */
export const TJMT_AZURE_COLLECTION_PRESETS: AzureCollectionPreset[] = [
  {
    id: 'nucleoia',
    department: 'NIA Hub',
    label: 'NucleoIA',
    description: 'Núcleo de Inteligência Artificial — equipe principal do contrato e acompanhamento de projetos.',
    base_url: 'https://azure-devops.tjmt.jus.br',
    organization: 'NucleoIA',
    collection_url: 'https://azure-devops.tjmt.jus.br/NucleoIA',
    recommended_projects: [
      { name: 'Inteligência Artificial', defaultSelected: true },
      { name: 'Hannah', defaultSelected: true },
    ],
  },
  {
    id: 'dapi',
    department: 'DAPI',
    label: 'Coleção DAPI',
    description:
      'Departamento de Aprimoramento da 1ª Instância — colaboradores com apontamentos nesta coleção (ex.: Inteligência Artificial e Automação).',
    base_url: 'https://azure-devops.tjmt.jus.br',
    organization: 'DAPI',
    collection_url: 'https://azure-devops.tjmt.jus.br/DAPI',
    recommended_projects: [
      {
        name: 'Inteligência Artificial e Automação - IAA',
        hint: 'Quadro principal de Tasks na DAPI (confirmar nome exato após carregar do Azure).',
        defaultSelected: true,
      },
    ],
  },
]

export function defaultProjectsForPreset(preset: AzureCollectionPreset): string[] {
  return preset.recommended_projects.filter((p) => p.defaultSelected).map((p) => p.name)
}

export function connectionForPreset<T extends { organization: string }>(
  connections: T[],
  preset: AzureCollectionPreset,
): T | undefined {
  return connections.find(
    (c) => c.organization.toLowerCase() === preset.organization.toLowerCase(),
  )
}

export function findPresetByOrganization(organization: string): AzureCollectionPreset | undefined {
  const key = organization.trim().toLowerCase()
  return TJMT_AZURE_COLLECTION_PRESETS.find((p) => p.organization.toLowerCase() === key)
}

export function findPresetById(id: string): AzureCollectionPreset | undefined {
  return TJMT_AZURE_COLLECTION_PRESETS.find((p) => p.id === id)
}

export function parseCollectionUrl(input: string): Pick<AzureCollectionPreset, 'base_url' | 'organization'> | null {
  const trimmed = input.trim()
  if (!trimmed) return null
  try {
    const url = new URL(trimmed)
    const segment = url.pathname.split('/').filter(Boolean)[0]
    if (!segment) return null
    return {
      base_url: `${url.protocol}//${url.host}`,
      organization: decodeURIComponent(segment),
    }
  } catch {
    return null
  }
}

export function presetIdForDraft(base_url: string, organization: string): string {
  const match = TJMT_AZURE_COLLECTION_PRESETS.find(
    (p) =>
      p.base_url === base_url.trim() &&
      p.organization.toLowerCase() === organization.trim().toLowerCase(),
  )
  return match?.id ?? ''
}
