import CheckboxCard from '../ui/CheckboxCard';
import FormSection from './FormSection';

/** Coming soon: shown, but turned off until the backend supports them. */
export default function ModulesSection({ modules, selected, onToggle }) {
  return (
    <FormSection
      step={4}
      title="Managed Infrastructure Modules"
      description="Coming soon: databases, caches and other services that DevFlow will run next to your app."
    >
      <div className="check-grid">
        {modules.map((module) => (
          <CheckboxCard
            key={module.id}
            title={module.name}
            description={module.description}
            checked={selected.has(module.id)}
            disabled
            badge="Soon"
            onChange={(checked) => onToggle(module.id, checked)}
          />
        ))}
      </div>
    </FormSection>
  );
}
