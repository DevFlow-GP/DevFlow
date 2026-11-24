import CheckboxCard from '../ui/CheckboxCard';
import FormSection from './FormSection';

export default function ModulesSection({ modules, selected, onToggle }) {
  return (
    <FormSection
      step={4}
      title="Managed Infrastructure Modules"
      description="Not saved yet: managed modules arrive with deploys. Pick what you'll need."
    >
      <div className="check-grid">
        {modules.map((module) => (
          <CheckboxCard
            key={module.id}
            title={module.name}
            description={module.description}
            checked={selected.has(module.id)}
            onChange={(checked) => onToggle(module.id, checked)}
          />
        ))}
      </div>
    </FormSection>
  );
}
