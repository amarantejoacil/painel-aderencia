import { Label } from '@/components/ui/label'
import type { AzureCollectionFilterValue } from '@/lib/azureCollectionFilter'
import { useAzureCollectionFilter } from '@/hooks/useAzureCollectionFilter'

type Props = {
  className?: string
  id?: string
  /** Controle externo (ex.: módulo projetos com organization obrigatório) */
  value?: AzureCollectionFilterValue
  onChange?: (value: AzureCollectionFilterValue) => void
  hideAllOption?: boolean
}

export function AzureCollectionFilter({
  className,
  id = 'azure-collection-filter',
  value: controlledValue,
  onChange,
  hideAllOption = false,
}: Props) {
  const hook = useAzureCollectionFilter()
  const value = controlledValue ?? hook.value
  const setValue = onChange ?? hook.setValue
  const options = hideAllOption
    ? hook.options.filter((item) => item.value !== 'all')
    : hook.options

  return (
    <div className={className}>
      <Label htmlFor={id}>Fonte / Coleção</Label>
      <select
        id={id}
        className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-sm"
        value={value}
        onChange={(event) => setValue(event.target.value as AzureCollectionFilterValue)}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
            {option.organization && option.value !== 'all' ? ` (${option.organization})` : ''}
          </option>
        ))}
      </select>
    </div>
  )
}
