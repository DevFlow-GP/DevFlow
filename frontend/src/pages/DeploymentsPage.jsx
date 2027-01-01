import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import Page from '../components/layout/Page';
import PageHeader from '../components/layout/PageHeader';
import WorkspaceSideNav from '../components/projects/WorkspaceSideNav';
import Alert from '../components/ui/Alert';
import AsyncContent from '../components/ui/AsyncContent';
import Button from '../components/ui/Button';
import DataTable from '../components/ui/DataTable';
import EmptyState from '../components/ui/EmptyState';
import LiveUrl from '../components/ui/LiveUrl';
import Modal from '../components/ui/Modal';
import StatusBadge from '../components/ui/StatusBadge';
import { ROUTES, projectRoute } from '../config/navigation';
import { useSession } from '../context/SessionContext';
import usePolling from '../hooks/usePolling';
import { api } from '../services/api';
import { formatRelative } from '../utils/formatDate';
import { deploymentStatusKey } from '../utils/status';

/** The deployments, and who is signed in: only a project's owner may delete its deployment. */
async function fetchDeployments() {
  const [deployments, me] = await Promise.all([api.getDeployments(), api.getMe()]);
  return deployments.map((item) => ({ ...item, mine: item.owner_id === me.id }));
}

/** Apps running on Cloud Run. Deleting one is a Jenkins build; the row disappears when it finishes. */
export default function DeploymentsPage() {
  const { workspace } = useSession();
  const state = usePolling(fetchDeployments, {
    shouldPoll: (rows) => Boolean(rows?.some((row) => row.status === 'deleting')),
  });
  const [selected, setSelected] = useState(null); // the row being confirmed
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState(null);
  const closeConfirm = useCallback(() => setSelected(null), []);

  const remove = async () => {
    setDeleting(true);
    setError(null);
    try {
      await api.deleteDeployment(selected.project_id);
      await state.refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setDeleting(false);
      setSelected(null);
    }
  };

  const columns = [
    {
      key: 'project',
      header: 'Project',
      render: (row) => (
        <Link to={projectRoute(row.project_id)} className="project-name">
          {row.project_name}
        </Link>
      ),
    },
    { key: 'status', header: 'Status', render: (row) => <StatusBadge status={deploymentStatusKey(row)} /> },
    {
      key: 'url',
      header: 'Live URL',
      render: (row) =>
        row.url ? <LiveUrl url={row.url} /> : <span className="text-placeholder">Failed to start</span>,
    },
    {
      key: 'deployed',
      header: 'Deployed',
      className: 'cell-muted',
      render: (row) => (row.deployed_at ? formatRelative(row.deployed_at) : '—'),
    },
    {
      key: 'actions',
      header: 'Actions',
      align: 'right',
      // Also offered while deleting: that build may have stopped without finishing.
      render: (row) =>
        row.mine ? (
          <Button variant="danger" size="xs" icon="delete" onClick={() => setSelected(row)}>
            {row.status === 'live' || row.status === 'failed' ? 'Delete' : 'Delete again'}
          </Button>
        ) : (
          <span className="text-placeholder">Owner only</span>
        ),
    },
  ];

  return (
    <Page variant="sidebar">
      <WorkspaceSideNav workspace={workspace} />

      <main className="page-main">
        <div className="container container--6xl stack">
          <PageHeader title="Deployments" description="Apps that are online, from your projects and your team's." />
          {error && (
            <Alert tone="error" icon="error" title="Couldn't delete the deployment">
              {error}
            </Alert>
          )}
          <AsyncContent state={state} loadingLabel="Loading deployments…">
            {(rows) =>
              rows.length === 0 ? (
                <EmptyState
                  icon="rocket_launch"
                  title="Nothing is deployed"
                  description="An app appears here after a successful build of its project."
                  action={<Button to={ROUTES.projects}>Go to projects</Button>}
                />
              ) : (
                <div className="table-card">
                  <div className="table-scroll">
                    <DataTable columns={columns} rows={rows} getRowKey={(row) => row.project_id} />
                  </div>
                </div>
              )
            }
          </AsyncContent>
        </div>
      </main>

      <Modal
        open={Boolean(selected)}
        onClose={closeConfirm}
        title={`Delete the deployment of ${selected?.project_name}?`}
        actions={
          <>
            <Button variant="ghost" onClick={closeConfirm} disabled={deleting}>
              Cancel
            </Button>
            <Button variant="danger" icon="delete" onClick={remove} disabled={deleting}>
              {deleting ? 'Starting…' : 'Delete deployment'}
            </Button>
          </>
        }
      >
        The app goes offline and its images are deleted. The project stays, and its next build deploys it again.
      </Modal>
    </Page>
  );
}
