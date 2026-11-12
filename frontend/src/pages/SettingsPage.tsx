import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AzureDevOpsConnectionsSection } from '@/components/settings/AzureDevOpsConnectionsSection'
import { GeminiSettingsSection } from '@/components/settings/GeminiSettingsSection'
import { InconsistenciesReportSettingsSection } from '@/components/settings/InconsistenciesReportSettingsSection'
import { ProjectTrackingScopesSection } from '@/components/settings/ProjectTrackingScopesSection'
import { cn } from '@/lib/utils'

type SettingsTab = 'azure' | 'projects' | 'adherence' | 'ai'

export function SettingsPage() {
  const [activeTab, setActiveTab] = useState<SettingsTab>('azure')

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold">Configurações</h2>
        <p className="mt-1 text-sm text-muted">
          Integrações, acompanhamento de projetos, relatório de aderência e inteligência artificial.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-line pb-1">
        {(
          [
            ['azure', 'Azure DevOps'],
            ['projects', 'Acompanhamento de Projetos'],
            ['adherence', 'Aderência'],
            ['ai', 'Inteligência Artificial'],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={cn(
              'rounded-t-md px-4 py-2 text-sm font-medium',
              activeTab === id ? 'bg-paper text-accent shadow-sm' : 'text-muted hover:text-ink',
            )}
            onClick={() => setActiveTab(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {activeTab === 'projects' ? <ProjectTrackingScopesSection /> : null}
      {activeTab === 'adherence' ? <InconsistenciesReportSettingsSection /> : null}
      {activeTab === 'ai' ? <GeminiSettingsSection /> : null}
      {activeTab === 'azure' ? <AzureDevOpsConnectionsSection /> : null}

      {activeTab === 'azure' ? (
        <p className="text-sm text-muted">
          A sincronização na página de{' '}
          <Link to="/importacao" className="font-medium text-accent hover:underline">
            Importação
          </Link>{' '}
          consulta todas as coleções ativas. Vincule cada colaborador às coleções e projetos corretos em{' '}
          <Link to="/colaboradores" className="font-medium text-accent hover:underline">
            Colaboradores
          </Link>
          .
        </p>
      ) : null}
    </div>
  )
}
