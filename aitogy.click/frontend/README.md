# Aitogy Connect frontend

This folder is presentation only and is served by the FastAPI control plane.

- `index.html` is the landing shell; its page is rendered by `js/landing.js`.
- `app.html` is the authenticated dashboard shell; device rows are rendered by the dashboard modules.
- `login.html` is the sign-in shell.
- `css/dashboard/` contains small dashboard styles by responsibility: base layout, devices table and terminal dialog.
- `js/dashboard/` contains small dashboard modules: API, state, devices rendering, shell transport and the entrypoint.
- `css/`, `js/` and `assets/` are source files; keep HTML free of inline CSS and application logic.
- `dist/` is the only public directory and is mounted as `/assets`.

Build the public files after changing UI source:

```powershell
python aitogy.click/scripts/build_frontend.py
```

There is no browser server inside the Linux agent.
