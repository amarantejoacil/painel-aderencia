import { TJMT_AZURE_COLLECTION_PRESETS } from '@/lib/azureDevOpsCollectionPresets'

export const AZURE_COLLECTION_FILTER_STORAGE = 'painel.azureCollectionFilter'

/** all = sem filtro; caso contrário = código da organização no Azure */
export type AzureCollectionFilterValue = 'all' | string

export type AzureCollectionFilterOption = {
  value: AzureCollectionFilterValue
  label: string
  organization?: string
}

export const AZURE_COLLECTION_FILTER_OPTIONS: AzureCollectionFilterOption[] = [
  { value: 'all', label: 'Todas as coleções' },
  ...TJMT_AZURE_COLLECTION_PRESETS.map((preset) => ({
    value: preset.organization,
    label: preset.department,
    organization: preset.organization,
  })),
]

export function parseAzureCollectionFilter(raw: string | null): AzureCollectionFilterValue {
  if (!raw || raw === 'all') return 'all'
  const match = TJMT_AZURE_COLLECTION_PRESETS.find(
    (p) => p.organization.toLowerCase() === raw.trim().toLowerCase(),
  )
  return match ? match.organization : 'all'
}

export function labelForAzureCollectionFilter(value: AzureCollectionFilterValue): string {
  if (value === 'all') return 'Todas as coleções'
  const preset = TJMT_AZURE_COLLECTION_PRESETS.find(
    (p) => p.organization.toLowerCase() === value.toLowerCase(),
  )
  return preset?.department ?? value
}

export function appendAzureOrganizations(
  params: URLSearchParams,
  filter: AzureCollectionFilterValue,
): void {
  if (filter === 'all') return
  params.append('azure_organizations', filter)
}

export function appendProjectOrganization(
  params: URLSearchParams,
  filter: AzureCollectionFilterValue,
): void {
  if (filter === 'all') {
    const primary = TJMT_AZURE_COLLECTION_PRESETS[0]?.organization ?? 'NucleoIA'
    params.set('organization', primary)
    return
  }
  params.set('organization', filter)
}
