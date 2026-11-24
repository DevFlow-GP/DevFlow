import { useId } from 'react';
import FormField from '../ui/FormField';
import Select from '../ui/Select';
import FormSection from './FormSection';
import { APP_NAME_MAX_LENGTH, APP_NAME_RULES } from '../../utils/appName';

/** `nameError` replaces the hint when the name breaks the rules. `domain` is null until deploys exist. */
export default function ProjectSpecSection({
  name,
  onNameChange,
  nameError,
  domain,
  environment,
  environments,
  onEnvironmentChange,
}) {
  const nameId = useId();
  const environmentId = useId();
  const hint = domain ? `Live domain: ${domain}` : `Also names the Jenkins job and the image. ${APP_NAME_RULES}`;

  return (
    <FormSection step={1} title="Project Specification">
      <div className="form-grid form-grid--2">
        <FormField
          label="Workload Identifier"
          htmlFor={nameId}
          hint={nameError ? <span className="text-error">{nameError}</span> : hint}
        >
          <input
            id={nameId}
            type="text"
            className="input input--mono"
            value={name}
            maxLength={APP_NAME_MAX_LENGTH}
            autoCapitalize="off"
            spellCheck={false}
            aria-invalid={Boolean(nameError)}
            onChange={(event) => onNameChange(event.target.value)}
          />
        </FormField>
        <FormField label="Target Environment" htmlFor={environmentId} hint="Not saved yet: deploys aren't connected.">
          <Select
            id={environmentId}
            options={environments}
            value={environment}
            onChange={(event) => onEnvironmentChange(event.target.value)}
          />
        </FormField>
      </div>
    </FormSection>
  );
}
