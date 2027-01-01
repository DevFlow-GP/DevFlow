import { useId } from 'react';
import ChoiceCard from '../ui/ChoiceCard';
import FormField from '../ui/FormField';
import Icon from '../ui/Icon';
import FormSection from './FormSection';

/**
 * The pipeline (JTE template) that builds the project, from GET /pipelines.
 * The start command only applies when DevFlow writes the Dockerfile, so it's
 * hidden for the "own Dockerfile" pipeline.
 */
export default function FrameworkSection({
  pipelines,
  value,
  onChange,
  detectedFrom,
  startCommand,
  onStartCommandChange,
  port,
  onPortChange,
}) {
  const startId = useId();
  const portId = useId();
  const selected = pipelines.find((pipeline) => pipeline.id === value);

  return (
    <FormSection
      step={3}
      title="Framework & Build Pipeline"
      description={
        detectedFrom
          ? `Picked from the repository's language (${detectedFrom}). Change it if that's wrong.`
          : 'The pipeline that builds, tests and packages the code.'
      }
    >
      <div className="choice-grid" role="radiogroup" aria-label="Pipeline">
        {pipelines.map((pipeline) => (
          <ChoiceCard
            key={pipeline.id}
            name="pipeline"
            value={pipeline.id}
            checked={value === pipeline.id}
            onChange={onChange}
            title={pipeline.name}
            description={pipeline.supported ? pipeline.description.split('. ')[0] : 'Not available yet'}
            disabled={!pipeline.supported}
            badge={pipeline.supported ? undefined : 'Soon'}
          />
        ))}
      </div>
      {selected && (
        <div className="notice">
          <Icon name="info" size="sm" className="text-primary" />
          <span>{selected.description}</span>
        </div>
      )}
      {selected && (
        <div className="form-grid form-grid--3">
          {selected.id !== 'dockerfile' && (
            <FormField
              label="Start command (optional)"
              htmlFor={startId}
              className="form-grid__span-2"
              hint="Used when the repo has no Dockerfile. Empty: the Procfile's web: line, else main.py or app.py."
            >
              <input
                id={startId}
                type="text"
                className="input input--mono"
                placeholder="uvicorn main:app --host 0.0.0.0 --port $PORT"
                maxLength={1000}
                value={startCommand}
                onChange={(event) => onStartCommandChange(event.target.value)}
              />
            </FormField>
          )}
          <FormField label="Port (optional)" htmlFor={portId} hint="The port the app listens on. Default 8000.">
            <input
              id={portId}
              type="number"
              className="input input--mono"
              placeholder="8000"
              min={1}
              max={65535}
              value={port}
              onChange={(event) => onPortChange(event.target.value)}
            />
          </FormField>
        </div>
      )}
    </FormSection>
  );
}
