
# EC2 automated private staging deployment

Target: existing Amazon Linux 2023 server, ec2-user, Python 3.13, PostgreSQL 16, app bound to 127.0.0.1:8001.
No inbound port, GitHub SSH secret, self-hosted GitHub Actions runner, or change to LearniKal is required.

1. Clone the repository at /opt/pythonmanager, owned by ec2-user. Install Python 3.13 and its venv support.
2. Provision the dedicated pythonmanager database and pythonmanager_app login. Create /opt/pythonmanager/.env (mode 0600) from .env.example with a random SECRET_KEY, a URL-encoded postgresql+psycopg:// URI and AUTO_INIT_DB=0. Do not commit credentials.
3. Enable user-service lingering once: sudo loginctl enable-linger ec2-user.
4. From the checked-out revision containing these files, run bash deploy/ec2/install.sh as ec2-user.
5. The timer checks deploy/staging every two minutes. That branch is advanced only on successful main CI; restrict branch writes to trusted maintainers/workflow and avoid manually advancing it. The first release creates the initial tables and sample data.
6. Inspect systemctl --user status pythonmanager-deploy.timer and journalctl --user -u pythonmanager-deploy.service -n 80 --no-pager.

Manual retry: remove /opt/pythonmanager/.deploy/failed after investigating and run systemctl --user start pythonmanager-deploy.service. 
The script prepares a separate venv, switches a symlink, restarts Gunicorn, checks the database and home page, and rolls back code if health checks fail. It retains the previous successful release. Do not start a separate Gunicorn on port 8001.
This is private staging only. Do not add a public Nginx route before security review. Database schema changes need a separately reviewed migration and backup strategy; code rollback does not roll back database changes. Deployment scripts and user service units are installed once and need an explicit reinstall if they themselves change. No hosting or AWS changes are performed by GitHub.
