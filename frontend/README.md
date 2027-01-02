# DevFlow Frontend

The DevFlow website, built with React and Vite. Live at <https://app.devflow.website>.

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # production build in dist/
```

It needs the [backend](../backend/README.md) running on `http://localhost:8000`. To use another
address, copy `.env.example` to `.env.local`.

The `Dockerfile` serves the build with nginx. The image isn't tied to one server: `set-api-url.sh`
writes `API_BASE_URL` into the files when the container starts. To publish a new version, see
[Publish the website](https://github.com/DevFlow-GP/infra/blob/main/Ansible/README.md#publish-the-website).

## Routes

| Path                                   | Page                                                      | Login |
| -------------------------------------- | --------------------------------------------------------- | ----- |
| `/`                                    | Landing page                                              |       |
| `/auth`                                | Create account (`?mode=signin` for sign in)               |       |
| `/forgot-password`                     | Request a password reset email                            |       |
| `/reset-password?token=…`              | Choose a new password (link from the email)               |       |
| `/verify-email?token=…`                | Confirm the email address (link from the email)           |       |
| `/projects`                            | Projects list; a row opens the project                    | yes   |
| `/projects/new`                        | New project form; creates the project and starts a build  | yes   |
| `/projects/:projectId`                 | Project: live address, Run build, history, settings       | yes   |
| `/projects/:projectId/builds/:number`  | One build: stages and live console log                    | yes   |
| `/deployments`                         | Apps that are online, with Delete                         | yes   |
| `/integrations/github`                 | Connect GitHub                                            | yes   |
| `/settings`                            | Account: profile, email verification, password, delete    | yes   |

`/dashboard` and `/job` (the old mock screens) redirect to `/projects`.

Builds are polled while they run (`hooks/usePolling.js`): the project page every 3 s,
the build page every 2.5 s. Stages are read from Jenkins' `[Pipeline]` markers in the
log (`utils/jenkinsLog.js`) until the backend exposes them.

## Unfinished features

Planned features stay visible, but turned off and labelled "Soon": target environment, add-on
modules and pasted code on the New Project form, the Node.js and Go pipelines, traffic and resource
numbers on the project page, "Open in Jenkins", and some menu items. Menu items are marked with
`soon: true` in `config/navigation.js`.

## Structure

```
public/api/            Static copy for the landing page, auth page and New Project options
src/
  services/api.js      All data fetching (swap VITE_API_BASE_URL for a real API)
  hooks/useApi.js      { data, loading, error, reload } for any fetcher
  context/             ThemeContext (light/dark), SessionContext (user + workspace)
  config/navigation.js Routes and navigation menus
  utils/               classNames, status mapping, notifications, inline-code formatter
  styles/global.css    Design tokens, light/dark themes and every component style
  components/
    ui/                Reusable primitives (Button, Card, DataTable, Modal, …)
    layout/            Navbar, mobile nav, side nav, page shells
    landing/ projects/ project/ new-project/ job/ integrations/ auth/   Feature components
    dashboard/         Traffic, resource and replica widgets, unused until we have that data
  pages/               One file per screen
```

## Theming

Colors are CSS custom properties defined on `:root` / `[data-theme='dark']` and
`[data-theme='light']` in `src/styles/global.css`. The navbar toggle switches
themes and remembers the choice in `localStorage` (default: light).

The `--flow-*` colors are the line from the logo. It is drawn by `ui/Logo.jsx`,
`landing/PipelineLine.jsx` (hero) and `ui/StageLine.jsx` (build page).
