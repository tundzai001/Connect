# Move the production environment file out of Git

`aitogy.click/.env` was tracked and is removed from the repository. Its values
remain exposed in Git history. Rotate every active credential stored there,
including database, authentication, MQTT, agent and TURN secrets. Coordinate
rotation with the affected services and agents.

Before deploying the commit that removes this file, back up the existing
production `.env` outside the checkout with restricted permissions. Deploy the
commit, then restore the file before starting the backend. Verify the backend
reads the intended configuration and that dependent services can authenticate.
Keep the backup until the deployment and credential rotation are verified.

The local working copy is not deleted by the preparation command
`git rm --cached`; a Git checkout updating to the removal commit may delete its
tracked copy. Never commit the restored file. New installations can start from
`aitogy.click/.env.example` and supply secrets through their deployment system.
