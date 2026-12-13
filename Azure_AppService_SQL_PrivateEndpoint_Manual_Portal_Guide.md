# Azure App Service + Azure SQL Private Endpoint

## Manual Azure Portal Deployment Guide --- PeopleDesk Employee Management

**Goal:** Re-create the project manually in Azure Portal, create the SQL
schema through SSMS, deploy the Flask application, and prove App Service
reaches Azure SQL through its Private Endpoint.

**Known lab values** - Region: Central India - Resource group:
`RG-AppService-Lab` - VNet: `VNET-App-Lab` - App Service integration
subnet: `snet-appservice` - Private Endpoint subnet:
`snet-private-endpoint` - App Service Plan: `ASP-RGAppServiceLab-be62` -
Web App: `ASP-App-Lab` - SQL logical server: `sqlserver-lab-rajiv` -
Database: `AppServiceDB` - SQL Private Endpoint: `pe-sql-lab` - Private
DNS zone: `privatelink.database.windows.net` - Private Endpoint IP
observed in the completed lab: `10.0.2.4` - Runtime: Linux / Python
3.12 - App startup command:
`gunicorn --bind=0.0.0.0 --timeout 600 app:app`

> Names such as Web App and SQL Server must be globally unique. If Azure
> says a name is unavailable, choose a new one and consistently update
> the app settings and DNS references. The original notes did not
> preserve every exact original portal selection (for example, all CIDRs
> and SQL admin credentials), so example address ranges below must be
> checked for overlap before use.

------------------------------------------------------------------------

## 1. Understand the architecture

``` text
Browser
  |
  | HTTPS
  v
Azure App Service (Linux, Python 3.12)
  |
  | Regional VNet Integration (outbound)
  v
VNET-App-Lab
  |-- snet-appservice (delegated: Microsoft.Web/serverFarms)
  |
  |-- snet-private-endpoint
         |
         +-- pe-sql-lab (private IP: 10.0.2.4 in this lab)
                  |
                  v
          Azure SQL logical server
                  |
                  v
          AppServiceDB / dbo.Employees
```

-   **App Service Plan** supplies compute capacity and pricing tier.
-   **Web App** hosts the Flask application.
-   **VNet Integration** gives the Web App outbound access to private
    resources in the VNet.
-   **Private Endpoint** gives SQL Server a private IP inside the VNet.
-   **Private DNS** makes the SQL hostname resolve to that private IP
    from the VNet.
-   The website itself remains publicly reachable over HTTPS unless you
    separately restrict inbound access. A private SQL connection does
    not make the website private.

Microsoft's App Service VNet integration guidance requires a dedicated,
empty subnet delegated to `Microsoft.Web/serverFarms`; `/26` or larger
is recommended for growth. Keep the Private Endpoint in a different
subnet. See [Microsoft: Enable VNet
Integration](https://learn.microsoft.com/en-us/azure/app-service/configure-vnet-integration-enable)
and [VNet Integration
overview](https://learn.microsoft.com/en-us/azure/app-service/overview-vnet-integration).

## 2. Prerequisites

-   Azure subscription and permissions to create networking, App
    Service, SQL, and Private Endpoint resources.
-   SSMS installed.
-   A SQL admin login and strong password. Do not put the password in
    this file, Git, screenshots, or application source.
-   The working Flask project folder or final ZIP from the earlier lab.
-   PowerShell on the machine used to package and upload the ZIP.

## 3. Create the Resource Group

1.  Sign in at [Azure Portal](https://portal.azure.com).
2.  Search **Resource groups**.
3.  Select **Create**.
4.  Choose your subscription.
5.  Resource group name: `RG-AppService-Lab`.
6.  Region: **Central India**.
7.  Select **Review + create**, then **Create**.

**Why:** The Resource Group is the logical container for all project
resources.

## 4. Create the VNet and two subnets

### 4.1 Create the VNet

1.  Search **Virtual networks** → **Create**.
2.  **Basics**:
    -   Resource group: `RG-AppService-Lab`
    -   Name: `VNET-App-Lab`
    -   Region: Central India
3.  Go to **IP Addresses**.
4.  Set VNet IPv4 address space to `10.0.0.0/16` (example; use a
    non-overlapping range in your environment).
5.  Create these two subnets:

  Subnet                    Address range   Purpose
  ------------------------- --------------- ------------------------------
  `snet-appservice`         `10.0.1.0/24`   App Service VNet Integration
  `snet-private-endpoint`   `10.0.2.0/24`   SQL Private Endpoint

6.  If the wizard creates a default subnet, edit/remove it so the two
    named subnets are present.
7.  Select **Review + create** → **Create**.

### 4.2 Delegate the App Service subnet

1.  Open `VNET-App-Lab` → **Subnets**.
2.  Select `snet-appservice`.
3.  Under **Subnet delegation**, choose `Microsoft.Web/serverFarms`.
4.  Save.

Keep this subnet dedicated to App Service integration. Do not put the
SQL Private Endpoint in it. The Private Endpoint belongs in
`snet-private-endpoint`.

## 5. Create the Azure SQL logical server

1.  Search **SQL servers** → **Create**.
2.  **Basics**:
    -   Resource group: `RG-AppService-Lab`
    -   Server name: `sqlserver-lab-rajiv` (or a globally unique
        alternative)
    -   Region: Central India
    -   Authentication: SQL authentication for this lab, unless your
        environment requires another method
    -   Server admin login: choose your own login
    -   Password: choose a strong password and store it securely
3.  On **Networking**, public access may be used temporarily for initial
    SSMS setup. If enabled, restrict the firewall to your current client
    IP only.
4.  Select **Review + create** → **Create**.

## 6. Create the SQL database

1.  Open SQL Server `sqlserver-lab-rajiv`.
2.  Select **Databases** → **Create**.
3.  Database name: `AppServiceDB`.
4.  Choose **Basic** for this lab if available and suitable.
5.  Review cost/configuration → **Create**.

## 7. Connect to SQL using SSMS

If your workstation is outside the VNet, the private endpoint will not
be reachable from it unless it is connected through VPN/ExpressRoute or
another private network path. For initial setup, you can temporarily
allow only your current public IP in SQL Server → **Networking** →
**Firewall rules**.

1.  Open SSMS → **Connect** → **Database Engine**.
2.  Server name: `sqlserver-lab-rajiv.database.windows.net`.
3.  Authentication: SQL Server Authentication.
4.  Enter the SQL admin login and password.
5.  In **Options**, choose `AppServiceDB` as the database if needed.
6.  Connect.

Do not create a broad firewall rule allowing all IPs.

## 8. Create the Employees table in SSMS

1.  In SSMS Object Explorer, expand **Databases** → `AppServiceDB`.
2.  Right-click `AppServiceDB` → **New Query**.
3.  Run:

``` sql
USE [AppServiceDB];
GO

CREATE TABLE dbo.Employees
(
    EmployeeID   INT NOT NULL,
    EmployeeName VARCHAR(100) NOT NULL,
    Department   VARCHAR(50) NOT NULL,
    Salary       INT NOT NULL,
    CONSTRAINT PK_Employees PRIMARY KEY (EmployeeID)
);
GO
```

**Important:** In the completed lab, `EmployeeID` was not an `IDENTITY`
column. The Flask app generated the next ID itself. Keep the table and
application insert logic consistent.

If the table is empty, insert sample rows:

``` sql
INSERT INTO dbo.Employees (EmployeeID, EmployeeName, Department, Salary)
VALUES
(1, 'Aarav Sharma', 'IT', 45000),
(2, 'Priya Verma', 'HR', 35000),
(3, 'Rahul Singh', 'Finance', 35000);
GO
```

Do not run the insert again if the records already exist.

Verify:

``` sql
SELECT EmployeeID, EmployeeName, Department, Salary
FROM dbo.Employees
ORDER BY EmployeeID;
GO

SELECT
    COUNT(*) AS TotalEmployees,
    COUNT(DISTINCT Department) AS Departments,
    SUM(Salary) AS MonthlyPayroll,
    AVG(CAST(Salary AS BIGINT)) AS AverageSalary
FROM dbo.Employees;
GO
```

The completed dashboard showed 3 employees, 3 departments, ₹115,000
monthly payroll and ₹38,333 average salary. Your results depend on your
table data.

## 9. Create the SQL Private Endpoint

1.  Search **Private endpoints** → **Create**.
2.  **Basics**:
    -   Resource group: `RG-AppService-Lab`
    -   Name: `pe-sql-lab`
    -   Region: Central India
3.  **Resource**:
    -   Connection method: connect to an Azure resource in my directory
    -   Resource type: `Microsoft.Sql/servers`
    -   Resource: `sqlserver-lab-rajiv`
    -   Target sub-resource: `sqlServer`
4.  **Virtual Network**:
    -   VNet: `VNET-App-Lab`
    -   Subnet: `snet-private-endpoint`
5.  **DNS**:
    -   Integrate with a Private DNS zone.
    -   Select/create `privatelink.database.windows.net`.
    -   Ensure a DNS zone group is configured.
6.  Review + create → Create.
7.  Open `pe-sql-lab` and confirm the connection status is **Approved**.
8.  Note the assigned private IP. It was `10.0.2.4` in the completed
    lab; a new endpoint may get a different IP.

## 10. Verify Private DNS

1.  Search **Private DNS zones**.
2.  Open `privatelink.database.windows.net`.
3.  Open **Virtual network links** and confirm a link to `VNET-App-Lab`.
4.  Open **Recordsets**.
5.  Confirm an A record named `sqlserver-lab-rajiv` points to the SQL
    Private Endpoint IP (in the completed lab: `10.0.2.4`).

If the Private Endpoint wizard created the DNS zone group and A record
automatically, do not create a duplicate. Correct the existing record if
necessary.

## 11. Create the App Service Plan

1.  Search **App Service plans** → **Create**.
2.  Resource group: `RG-AppService-Lab`.
3.  Name: `ASP-RGAppServiceLab-be62` (or your chosen plan name).
4.  Operating system: **Linux**.
5.  Region: **Central India**.
6.  Pricing plan: **Basic B1**.
7.  Review + create → Create.

**Concept:** The App Service Plan defines the compute resources,
operating system, region, and pricing tier used by the Web App.

## 12. Create the Linux Web App

1.  Search **App Services** → **Create** → **Web App**.
2.  **Basics**:
    -   Resource group: `RG-AppService-Lab`
    -   Name: `ASP-App-Lab` (must be globally unique)
    -   Publish: **Code**
    -   Runtime stack: **Python 3.12**
    -   Operating system: **Linux**
    -   Region: Central India
    -   App Service Plan: select the plan from Step 11
3.  Review + create → Create.
4.  Open the Web App **Overview** and copy its **Default domain**. Use
    the exact hostname Azure assigns.

## 13. Configure App Service VNet Integration

1.  Open Web App `ASP-App-Lab`.
2.  Under **Networking**, select **VNet integration**.
3.  Select **Add VNet**.
4.  Choose `VNET-App-Lab`.
5.  Choose `snet-appservice` (not the Private Endpoint subnet).
6.  Add/confirm the integration and wait for it to show connected.

The integration subnet must be dedicated and delegated to
`Microsoft.Web/serverFarms`. See [Microsoft VNet Integration
setup](https://learn.microsoft.com/en-us/azure/app-service/configure-vnet-integration-enable).

## 14. Prepare the Flask application

Use the **working application source files** from the completed project.
The previous guide records the structure and dependency versions but not
every full source file, so do not recreate missing files from guessed
snippets.

Expected structure:

``` text
employee-management/
├── app.py
├── requirements.txt
├── startup.txt
├── .env.example
├── .gitignore
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   └── employees.html
└── static/
    └── css/
        └── style.css
```

`requirements.txt`:

``` text
Flask==3.1.1
gunicorn==23.0.0
pymssql==2.3.7
```

`startup.txt`:

``` text
gunicorn --bind=0.0.0.0 --timeout 600 app:app
```

The app reads these environment settings:

  Setting              Value
  -------------------- --------------------------------------------
  `DB_SERVER`          `sqlserver-lab-rajiv.database.windows.net`
  `DB_NAME`            `AppServiceDB`
  `DB_USER`            SQL login
  `DB_PASSWORD`        SQL login password
  `DB_PORT`            `1433`
  `FLASK_SECRET_KEY`   Long random secret

**Driver issue encountered:** The initial code used `encrypt=True`,
which caused `pymssql` to report
`connect() got an unexpected keyword argument 'encrypt'`. The source was
edited and the health endpoint subsequently connected successfully.
Preserve the exact working `app.py` from the final project ZIP; do not
re-add `encrypt=True`.

## 15. Configure App Service application settings in Azure Portal

1.  Open Web App → **Settings** → **Environment variables** (some portal
    layouts show **Configuration** → **Application settings**).
2.  Add these settings:

  Name                               Value
  ---------------------------------- --------------------------------------------
  `DB_SERVER`                        `sqlserver-lab-rajiv.database.windows.net`
  `DB_NAME`                          `AppServiceDB`
  `DB_USER`                          your SQL login
  `DB_PASSWORD`                      your SQL password
  `DB_PORT`                          `1433`
  `FLASK_SECRET_KEY`                 a long random secret
  `SCM_DO_BUILD_DURING_DEPLOYMENT`   `true`

3.  Save/Apply and accept the restart prompt.
4.  Never expose secret values in screenshots or commit them to Git. For
    production, use a dedicated least-privilege SQL login and consider
    Key Vault references.

## 16. Configure Python runtime and startup command

1.  Open Web App → **Settings** → **Configuration** (or General
    settings).
2.  Confirm Linux and Python 3.12.
3.  Set **Startup Command** to:

``` text
gunicorn --bind=0.0.0.0 --timeout 600 app:app
```

4.  Save and allow the app to restart.

## 17. Package the application ZIP using PowerShell

Open PowerShell in the parent directory containing
`employee-management`.

``` powershell
Compress-Archive -Path .\employee-management\* -DestinationPath .\employee-management-final.zip -Force
```

Verify its structure:

``` powershell
Remove-Item .\zip-test -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive -Path .\employee-management-final.zip -DestinationPath .\zip-test -Force
Get-ChildItem .\zip-test -Recurse
```

The extracted root must directly contain `app.py`, `requirements.txt`,
`startup.txt`, `templates`, and `static`. Do not package an extra
`employee-management` folder around those files. That nesting caused
`ModuleNotFoundError: No module named 'app'` during the first
deployment.

## 18. Deploy the ZIP

The Azure Portal does not expose a consistent local ZIP upload flow in
every App Service blade. Use this one PowerShell command for the
**application package deployment only** (all infrastructure above was
created manually in the Portal):

``` powershell
az webapp deploy --resource-group RG-AppService-Lab --name ASP-App-Lab --src-path .\employee-management-final.zip --type zip
```

Wait for deployment and site startup. If it stays on **Starting the
site**, inspect logs before deploying again.

Portal log locations: - Web App → **Monitoring → Log stream** - Web App
→ **Deployment Center** / deployment logs (menu varies by portal layout)

Optional diagnostic commands (not resource creation commands):

``` powershell
az webapp log config --resource-group RG-AppService-Lab --name ASP-App-Lab --application-logging filesystem --level information
az webapp log tail --resource-group RG-AppService-Lab --name ASP-App-Lab
az webapp ssh --resource-group RG-AppService-Lab --name ASP-App-Lab
```

## 19. Test the application

Use the exact **Default domain** copied from Web App Overview.

Open:

``` text
https://<DEFAULT-HOSTNAME>/
https://<DEFAULT-HOSTNAME>/employees
https://<DEFAULT-HOSTNAME>/health
```

Expected health response:

``` json
{"database":"AppServiceDB","status":"connected"}
```

Then: 1. Confirm the dashboard displays employee count, departments,
payroll, and average salary. 2. Open **Employees**. 3. Add a test
employee. 4. Confirm the new employee appears in the app. 5. In SSMS,
verify the inserted row:

``` sql
SELECT TOP (10) EmployeeID, EmployeeName, Department, Salary
FROM dbo.Employees
ORDER BY EmployeeID DESC;
```

## 20. Verify Private Endpoint connectivity from App Service

A successful `/health` response alone does not prove private routing.

1.  Open Cloud Shell.
2.  Start an SSH session:

``` powershell
az webapp ssh --resource-group RG-AppService-Lab --name ASP-App-Lab
```

3.  Inside the App Service SSH shell, run:

``` bash
nslookup sqlserver-lab-rajiv.database.windows.net
```

Expected DNS chain from the completed lab:

``` text
sqlserver-lab-rajiv.database.windows.net
    canonical name = sqlserver-lab-rajiv.privatelink.database.windows.net

Name: sqlserver-lab-rajiv.privatelink.database.windows.net
Address: 10.0.2.4
```

The address should match the IP shown on the SQL Private Endpoint. If
`nslookup` is missing, run `install-nettools` inside the SSH session.

## 21. Disable SQL public access and prove private-only connectivity

Before disabling public access, verify: - Private Endpoint state is
**Approved**. - Private DNS zone is linked to `VNET-App-Lab`. - SQL A
record points to the Private Endpoint IP. - App Service VNet Integration
is connected. - `/health` currently works.

Then: 1. Open SQL server → **Networking**. 2. Under **Public network
access**, select **Disable**. 3. Save. 4. Open the App Service `/health`
URL again. 5. Confirm it still reports `connected`. 6. Re-run `nslookup`
from App Service SSH and confirm the private IP.

If the app continues to connect while SQL public access is disabled and
DNS resolves to the endpoint IP, this is strong confirmation that the
app is using Private Endpoint connectivity.

**SSMS note:** After public access is disabled, an ordinary workstation
on the public internet cannot connect via the SQL private endpoint
unless it has private connectivity (for example, a VM in the VNet or
VPN/ExpressRoute). Do not re-enable broad public access just to make
SSMS work.

## 22. Troubleshooting

  ----------------------------------------------------------------------------------
  Symptom                                        Check
  ---------------------------------------------- -----------------------------------
  Azure default Python page                      ZIP root structure and deployment
                                                 completion

  `ModuleNotFoundError: No module named 'app'`   `app.py` must be at ZIP root;
                                                 startup command must use `app:app`

  Dependency installation failed                 Python 3.12, requirements, build
                                                 setting, deployment logs

  App stuck on "Starting the site"               Log stream; inspect Gunicorn/worker
                                                 startup

  Credentials not configured                     `DB_USER` and `DB_PASSWORD` App
                                                 Settings

  `unexpected keyword argument 'encrypt'`        Remove unsupported `encrypt=True`;
                                                 retain tested working source

  SQL hostname resolves publicly                 Check Private DNS zone, VNet link,
                                                 A record, and VNet Integration

  SQL connection timeout                         Check PE approval, DNS,
                                                 routing/NSG, SQL networking

  SSMS fails after public access disabled        Connect from VNet/VPN/ExpressRoute

  Employees table not found                      Confirm database `AppServiceDB`,
                                                 schema `dbo`, table `Employees`
  ----------------------------------------------------------------------------------

## 23. Final checklist

-   [ ] Resource Group created.
-   [ ] VNet created.
-   [ ] Two separate subnets created.
-   [ ] App Service subnet delegated to `Microsoft.Web/serverFarms`.
-   [ ] SQL logical server and `AppServiceDB` created.
-   [ ] SSMS connected and `dbo.Employees` created.
-   [ ] Sample records inserted and verified.
-   [ ] SQL Private Endpoint created and Approved.
-   [ ] Private DNS zone and VNet link configured.
-   [ ] SQL A record points to Private Endpoint IP.
-   [ ] Linux App Service Plan created.
-   [ ] Python 3.12 Web App created.
-   [ ] VNet Integration connected to `snet-appservice`.
-   [ ] App settings configured securely.
-   [ ] ZIP structure verified and application deployed.
-   [ ] Gunicorn starts; `/health` reports database connected.
-   [ ] Dashboard lists employees; insert test succeeds.
-   [ ] SQL public access disabled; app still connects.
-   [ ] App Service DNS resolves SQL FQDN to Private Endpoint IP.

**Final outcome:** PeopleDesk is hosted on Azure App Service and
reads/writes Azure SQL Database through App Service VNet Integration,
SQL Private Endpoint, and Private DNS.
