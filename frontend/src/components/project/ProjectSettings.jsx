import { useCallback, useEffect, useId, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import Alert from '../ui/Alert';
import Button from '../ui/Button';
import Card from '../ui/Card';
import FormField from '../ui/FormField';
import Modal from '../ui/Modal';
import Select from '../ui/Select';
import { ROUTES } from '../../config/navigation';
import { api } from '../../services/api';
import { APP_NAME_MAX_LENGTH, APP_NAME_RULES, isValidAppName } from '../../utils/appName';

/**
 * Rename, change branch, start command and port, delete. Only the owner can save;
 * others get the API's 403 message.
 *
 * The name is the app name, which is also the Jenkins job's name: renaming
 * renames the job on Jenkins, and the backend refuses a name that another
 * project or another Jenkins job already uses.
 */
export default function ProjectSettings({ project, onSaved }) {
  const navigate = useNavigate();
  const nameId = useId();
  const branchId = useId();
  const startId = useId();
  const portId = useId();
  const [name, setName] = useState(project.name);
  const [branch, setBranch] = useState(project.branch);
  const [startCommand, setStartCommand] = useState(project.start_command ?? '');
  const [port, setPort] = useState(project.port ? String(project.port) : '');
  const [branches, setBranches] = useState([project.branch]);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [switchingPush, setSwitchingPush] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .listGitHubBranches(project.repo_full_name)
      .then((result) => {
        if (cancelled) return;
        const names = result.branches.map((item) => item.name);
        if (!names.includes(project.branch)) names.unshift(project.branch);
        setBranches(names);
      })
      .catch(() => {
        /* GitHub unavailable: keep the current branch as the only option */
      });
    return () => {
      cancelled = true;
    };
  }, [project.repo_full_name, project.branch]);

  // The backend refuses both: the app would stay online with nothing managing it.
  const deployed = Boolean(project.deployment);

  const trimmedName = name.trim();
  const nameError = trimmedName && !isValidAppName(trimmedName) ? APP_NAME_RULES : null;
  const usesStartCommand = project.pipeline !== 'dockerfile';

  const changed = {};
  if (trimmedName && trimmedName !== project.name) changed.name = trimmedName;
  if (branch !== project.branch) changed.branch = branch;
  if (usesStartCommand && startCommand.trim() !== (project.start_command ?? '')) {
    changed.start_command = startCommand.trim() || null;
  }
  if ((port ? Number(port) : null) !== (project.port ?? null)) {
    changed.port = port ? Number(port) : null;
  }
  const dirty = Object.keys(changed).length > 0;

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      onSaved(await api.updateProject(project.id, changed));
      const text = changed.name && project.jenkins_job ? 'Saved, and the Jenkins job was renamed.' : 'Project settings updated.';
      setMessage({ tone: 'success', icon: 'check_circle', title: 'Saved', text });
    } catch (err) {
      setMessage({ tone: 'error', icon: 'error', title: "Couldn't save", text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const togglePushBuilds = async () => {
    const enable = !project.push_builds;
    setSwitchingPush(true);
    setMessage(null);
    try {
      onSaved(await api.setPushBuilds(project.id, enable));
      const text = enable ? `Every push to ${project.branch} now starts a build.` : 'Builds now only start from Run build.';
      setMessage({ tone: 'success', icon: 'check_circle', title: enable ? 'Build on push is on' : 'Build on push is off', text });
    } catch (err) {
      setMessage({ tone: 'error', icon: 'error', title: "Couldn't change build on push", text: err.message });
    } finally {
      setSwitchingPush(false);
    }
  };

  const closeConfirm = useCallback(() => setConfirmOpen(false), []);

  const remove = async () => {
    setDeleting(true);
    try {
      await api.deleteProject(project.id);
      navigate(ROUTES.projects, { replace: true });
    } catch (err) {
      setConfirmOpen(false);
      setDeleting(false);
      setMessage({ tone: 'error', icon: 'error', title: "Couldn't delete the project", text: err.message });
    }
  };

  return (
    <Card padding="lg" className="stack stack--md" id="settings">
      <h3 className="panel-title panel-title--flush">Project settings</h3>
      {message && (
        <Alert tone={message.tone} icon={message.icon} title={message.title}>
          {message.text}
        </Alert>
      )}
      <form className="form" onSubmit={save}>
        <FormField
          label="App name"
          htmlFor={nameId}
          hint={
            nameError ? (
              <span className="text-error">{nameError}</span>
            ) : deployed ? (
              "Can't be changed while the app is deployed."
            ) : (
              'Unique across DevFlow. Renaming also renames the Jenkins job; a name already in use is refused.'
            )
          }
        >
          <input
            id={nameId}
            className="input input--mono"
            value={name}
            maxLength={APP_NAME_MAX_LENGTH}
            disabled={deployed}
            autoCapitalize="off"
            spellCheck={false}
            aria-invalid={Boolean(nameError)}
            onChange={(e) => setName(e.target.value)}
          />
        </FormField>
        <FormField label="Branch to build" htmlFor={branchId} hint="Checked on GitHub when you save.">
          <Select id={branchId} options={branches} value={branch} onChange={(e) => setBranch(e.target.value)} />
        </FormField>
        {usesStartCommand && (
          <FormField
            label="Start command"
            htmlFor={startId}
            hint="Used when the repo has no Dockerfile. Empty: the Procfile's web: line, else main.py or app.py."
          >
            <input
              id={startId}
              className="input input--mono"
              placeholder="uvicorn main:app --host 0.0.0.0 --port $PORT"
              maxLength={1000}
              value={startCommand}
              onChange={(e) => setStartCommand(e.target.value)}
            />
          </FormField>
        )}
        <FormField label="Port" htmlFor={portId} hint="Empty: 8000.">
          <input
            id={portId}
            type="number"
            className="input input--mono"
            placeholder="8000"
            min={1}
            max={65535}
            value={port}
            onChange={(e) => setPort(e.target.value)}
          />
        </FormField>
        <FormField label="Jenkins job" hint="Created by DevFlow on the first build and named after the app.">
          <code>{project.jenkins_job ?? 'Not created yet'}</code>
        </FormField>
        <div className="button-row">
          <Button type="submit" icon="save" disabled={!dirty || Boolean(nameError) || saving}>
            {saving ? 'Saving…' : 'Save changes'}
          </Button>
        </div>
      </form>

      <div className="danger-zone">
        <div>
          <div className="setting-row__title">Build on push: {project.push_builds ? 'on' : 'off'}</div>
          <p className="text-muted danger-zone__text">
            {project.push_builds ? (
              <>
                Every push to <code>{project.branch}</code> starts a build.
              </>
            ) : (
              <>
                Turn on to start a build on every push to <code>{project.branch}</code>. DevFlow adds a webhook to the
                GitHub repository, so you need admin access to it.
              </>
            )}
          </p>
        </div>
        <Button variant="outline" icon="sync" onClick={togglePushBuilds} disabled={switchingPush}>
          {switchingPush ? 'Saving…' : project.push_builds ? 'Turn off' : 'Turn on'}
        </Button>
      </div>

      <div className="danger-zone">
        <div>
          <div className="danger-zone__title">Delete this project</div>
          <p className="text-muted danger-zone__text">
            {deployed ? (
              <>
                The app is still deployed. Delete it on the{' '}
                <Link to={ROUTES.deployments} className="link-btn link-btn--primary">
                  Deployments
                </Link>{' '}
                page first.
              </>
            ) : (
              <>
                Removes the project from DevFlow and deletes its Jenkins job with its build history. The GitHub
                repository isn&apos;t touched.
              </>
            )}
          </p>
        </div>
        <Button variant="danger" icon="delete" onClick={() => setConfirmOpen(true)} disabled={deployed}>
          Delete project
        </Button>
      </div>

      <Modal
        open={confirmOpen}
        onClose={closeConfirm}
        title={`Delete ${project.name}?`}
        actions={
          <>
            <Button variant="ghost" onClick={closeConfirm} disabled={deleting}>
              Cancel
            </Button>
            <Button variant="danger" icon="delete" onClick={remove} disabled={deleting}>
              {deleting ? 'Deleting…' : 'Delete project'}
            </Button>
          </>
        }
      >
        This can't be undone.
      </Modal>
    </Card>
  );
}
