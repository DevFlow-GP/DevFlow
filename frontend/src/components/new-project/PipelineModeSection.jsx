import Alert from '../ui/Alert';
import CodeBlock from '../ui/CodeBlock';
import SegmentedControl from '../ui/SegmentedControl';
import StageFlow from '../ui/StageFlow';
import StatusDot from '../ui/StatusDot';
import FormSection from './FormSection';

const MODE_OPTIONS = [
  { value: 'standard', label: 'Stages' },
  { value: 'advanced', label: 'Template source' },
];

/**
 * The stages every build of the project runs, and the template they come from:
 * both read from the JTE pipeline template by the backend (GET /pipelines).
 */
export default function PipelineModeSection({ mode, onModeChange, stages, script, error }) {
  if (!stages) {
    return (
      <FormSection step={5} title="Pipeline Stages">
        <Alert icon="info" title="Couldn't load the pipeline's stages">
          {error ?? 'The pipeline template is unavailable.'} The project can still be created; its build page shows
          the stages as they run.
        </Alert>
      </FormSection>
    );
  }

  return (
    <FormSection
      step={5}
      title="Pipeline Stages"
      description="What every build of this project runs, read from the JTE pipeline template Jenkins uses."
      actions={
        <SegmentedControl label="Pipeline view" options={MODE_OPTIONS} value={mode} onChange={onModeChange} />
      }
    >
      {mode === 'standard' ? (
        <div className="stage-strip">
          <div className="stage-strip__label">Pipeline stages</div>
          <div className="stage-strip__list">
            <StageFlow
              items={stages}
              getKey={(stage) => stage}
              renderItem={(stage) => (
                <span className="stage-chip">
                  <StatusDot tone="tertiary" size="md" />
                  {stage}
                </span>
              )}
            />
          </div>
        </div>
      ) : (
        <div className="code-panel">
          <div className="code-panel__header">
            <span className="code-panel__filename">pipeline_templates/user_apps/Jenkinsfile</span>
            <span className="code-panel__status">Read-only</span>
          </div>
          <CodeBlock code={script} />
        </div>
      )}
    </FormSection>
  );
}
