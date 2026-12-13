# Azure App Service + Azure SQL Database (Private Endpoint) --- End-to-End Lab Guide

> **Purpose:** Rebuild the PeopleDesk Employee Management application
> from scratch, deploy it to Azure App Service, connect it privately to
> Azure SQL Database, and verify that database traffic uses the SQL
> Private Endpoint.
>
> **Lab date/reference:** 13 December 2026\
> **Azure region used in this lab:** Central India\
> **Resource group:** `RG-AppService-Lab`\
> **Web App:** `ASP-App-Lab`\
> **SQL logical server:** `sqlserver-lab-rajiv`\
> **Database:** `AppServiceDB`

This guide is written as a repeatable assignment. Values that were not
captured exactly during the original lab (for example, VNet address
ranges, subnet names, SQL administrator password, and SQL firewall
settings) are clearly marked as values to choose or confirm. Do not
assume a placeholder is an existing resource value.

------------------------------------------------------------------------

## 1. Target architecture

``` text
Internet user
    |
    | HTTPS
    v
Azure App Service (Linux / Python 3.12)
Web App: ASP-App-Lab
    |
    | Regional VNet Integration (outbound)
    v
VNET-App-Lab
    |
    +-- snet-appservice       (delegated to Microsoft.Web/serverFarms)
    |
    +-- snet-private-endpoint (private endpoint subnet)
             |
             +-- SQL Private Endpoint: 10.0.2.4
                       |
                       v
             Azure SQL logical server
             sqlserver-lab-rajiv
                       |
                       v
             Database: AppServiceDB
             Table: dbo.Employees
```

**Important concepts**

-   **VNet Integration** gives the App Service a route to resources in
    the VNet. It is used for outbound traffic from the web app.
-   **Private Endpoint** gives the SQL logical server a private IP
    address inside the VNet.
-   **Private DNS** makes `sqlserver-lab-rajiv.database.windows.net`
    resolve through the `privatelink.database.windows.net` zone to the
    private endpoint IP.
-   The App Service remains publicly reachable over HTTPS unless access
    restrictions or private inbound access are separately configured.
    SQL being private does not make the website private.

## 2. Prerequisites

-   Azure subscription with permission to create resource groups, VNets,
    App Service, SQL Server, Private Endpoint, and Private DNS.
-   Azure CLI installed and authenticated, or Azure Cloud Shell.
-   SQL Server Management Studio (SSMS) installed on a machine that can
    reach the SQL server using the chosen connection method.
-   Python 3.12 and PowerShell for local application packaging.
-   A SQL administrator username and a strong password. Store the
    password securely; never commit it to Git or put it in this Markdown
    file.
-   A unique SQL logical-server name. Azure SQL server names are
    globally unique.

Login and select the subscription:

``` bash
az login
az account list --output table
az account set --subscription "<SUBSCRIPTION_ID_OR_NAME>"
az account show --output table
```

Set reusable variables in Bash/Cloud Shell:

``` bash
LOCATION="centralindia"
RG="RG-AppService-Lab"
VNET="VNET-App-Lab"
APP_SUBNET="snet-appservice"
PE_SUBNET="snet-private-endpoint"
PLAN="ASP-RGAppServiceLab-be62"
WEBAPP="ASP-App-Lab"
SQLSERVER="sqlserver-lab-rajiv"
DB="AppServiceDB"
```

> If rebuilding in another subscription, use a globally unique Web App
> name and SQL server name. The names above are the names used in this
> lab and may already exist.

## 3. Create the resource group

``` bash
az group create --name "$RG" --location "$LOCATION"
```

Verify:

``` bash
az group show --name "$RG" --output table
```

## 4. Create the VNet and two subnets

Choose a non-overlapping address range for your environment. The example
below uses `10.0.0.0/16`. The private endpoint address observed in this
lab was `10.0.2.4`; the PE subnet therefore needs to include that
address. Azure assigns the actual private endpoint IP during creation,
so verify it rather than hard-coding it.

``` bash
az network vnet create --resource-group "$RG" --name "$VNET" --location "$LOCATION" --address-prefixes 10.0.0.0/16 --subnet-name "$APP_SUBNET" --subnet-prefixes 10.0.1.0/24
```

Create the second subnet for the SQL Private Endpoint:

``` bash
az network vnet subnet create --resource-group "$RG" --vnet-name "$VNET" --name "$PE_SUBNET" --address-prefixes 10.0.2.0/24
```

Delegate the App Service integration subnet:

``` bash
az network vnet subnet update --resource-group "$RG" --vnet-name "$VNET" --name "$APP_SUBNET" --delegations Microsoft.Web/serverFarms
```

Check both subnets:

``` bash
az network vnet subnet list --resource-group "$RG" --vnet-name "$VNET" --output table
```

**Subnet rules**

-   The App Service integration subnet must be delegated to
    `Microsoft.Web/serverFarms`.
-   Do not place a Private Endpoint in the App Service integration
    subnet.
-   Keep the two subnets separate.
-   Ensure the address ranges do not overlap with peered networks or
    on-premises networks if those are part of your design.

## 5. Create the Azure SQL logical server and database

Create the SQL logical server. Enter a strong password when prompted; do
not save it in shell history or source control.

``` bash
read -s -p "SQL administrator password: " SQL_PASSWORD; echo
az sql server create --resource-group "$RG" --name "$SQLSERVER" --location "$LOCATION" --admin-user "<SQL_ADMIN_USERNAME>" --admin-password "$SQL_PASSWORD"
```

Replace `<SQL_ADMIN_USERNAME>` with the SQL administrator login you
choose. The original lab used a SQL administrator login configured by
the operator; do not assume the example username is valid in a new
environment.

Create the database:

``` bash
az sql db create --resource-group "$RG" --server "$SQLSERVER" --name "$DB" --service-objective Basic
```

Check:

``` bash
az sql server show --resource-group "$RG" --name "$SQLSERVER" --output table
az sql db show --resource-group "$RG" --server "$SQLSERVER" --name "$DB" --output table
```

### 5.1 Configure SQL networking for the lab

For the final private-only design, disable public network access after
the private endpoint and private DNS are configured and tested:

``` bash
az sql server update --resource-group "$RG" --name "$SQLSERVER" --enable-public-network false
```

If you need SSMS access from your workstation, note that disabling
public access will prevent a normal public SSMS connection. Use one of
these secure approaches:

1.  Connect from a VM that is inside the VNet (or connected through
    VPN/ExpressRoute), using the private endpoint DNS path.
2.  Temporarily enable public access and add only your current client IP
    firewall rule for initial setup, then remove the rule and disable
    public access after setup.
3.  Use an approved private connectivity method already provided by your
    organization.

Do not leave SQL public access enabled with broad firewall rules such as
`0.0.0.0` to `255.255.255.255`.

## 6. Create and configure the SQL Private Endpoint

Create the private endpoint in the PE subnet:

``` bash
az network private-endpoint create --resource-group "$RG" --name "pe-sql-lab" --vnet-name "$VNET" --subnet "$PE_SUBNET" --private-connection-resource-id "$(az sql server show --resource-group "$RG" --name "$SQLSERVER" --query id --output tsv)" --group-id sqlServer --connection-name "pe-sql-lab-connection"
```

Check the connection state:

``` bash
az network private-endpoint show --resource-group "$RG" --name "pe-sql-lab" --query "privateLinkServiceConnections[].privateLinkServiceConnectionState" --output json
```

The connection should show `Approved`.

Get the private IP assigned to the endpoint:

``` bash
az network private-endpoint show --resource-group "$RG" --name "pe-sql-lab" --query "customDnsConfigs[].ipAddresses[]" --output tsv
```

In the completed lab, the private endpoint IP was:

``` text
10.0.2.4
```

Your new deployment may receive a different address. Use the address
returned by Azure.

## 7. Configure Private DNS

Create the Private DNS zone:

``` bash
az network private-dns zone create --resource-group "$RG" --name "privatelink.database.windows.net"
```

Link it to the VNet:

``` bash
az network private-dns link vnet create --resource-group "$RG" --name "link-VNET-App-Lab" --zone-name "privatelink.database.windows.net" --virtual-network "$VNET" --registration-enabled false
```

Create the A record using the actual private endpoint IP. For this lab
the observed IP was `10.0.2.4`:

``` bash
az network private-dns record-set a create --resource-group "$RG" --zone-name "privatelink.database.windows.net" --name "$SQLSERVER"
az network private-dns record-set a add-record --resource-group "$RG" --zone-name "privatelink.database.windows.net" --record-set-name "$SQLSERVER" --ipv4-address "10.0.2.4"
```

If Azure automatically created the DNS zone group and record, inspect
the record first to avoid creating a duplicate:

``` bash
az network private-dns record-set a show --resource-group "$RG" --zone-name "privatelink.database.windows.net" --name "$SQLSERVER" --output json
```

Verify the VNet link:

``` bash
az network private-dns link vnet list --resource-group "$RG" --zone-name "privatelink.database.windows.net" --output table
```

> If the Private Endpoint wizard created a Private DNS zone group and
> automatically managed the A record, keep that configuration. Do not
> manually create a second conflicting record.

## 8. Create the App Service Plan and Linux Web App

Create a Linux App Service Plan on Basic B1:

``` bash
az appservice plan create --resource-group "$RG" --name "$PLAN" --location "$LOCATION" --is-linux --sku B1
```

Create the Python 3.12 Web App:

``` bash
az webapp create --resource-group "$RG" --plan "$PLAN" --name "$WEBAPP" --runtime "PYTHON:3.12"
```

Get the exact default hostname assigned by Azure:

``` bash
az webapp show --resource-group "$RG" --name "$WEBAPP" --query defaultHostName --output tsv
```

The hostname observed in this lab was:

``` text
asp-app-lab-bphmfchpe7g7eaft.centralindia-01.azurewebsites.net
```

Always use the hostname returned by the command. Do not assume it will
be the same in another deployment.

## 9. Configure App Service VNet Integration

Integrate the Web App with the delegated application subnet:

``` bash
az webapp vnet-integration add --resource-group "$RG" --name "$WEBAPP" --vnet "$VNET" --subnet "$APP_SUBNET"
```

Verify integration:

``` bash
az webapp vnet-integration list --resource-group "$RG" --name "$WEBAPP" --output json
```

The App Service must use the same VNet that is linked to the SQL Private
DNS zone.

## 10. Prepare the Flask Employee Management application

The deployed application is named **PeopleDesk**. It provides:

-   Overview dashboard with employee count, distinct departments, total
    monthly payroll, and average salary.
-   Employee listing page.
-   Add employee form.
-   `/health` endpoint that tests SQL connectivity.
-   SQL data retrieval from `dbo.Employees`.

### 10.1 Project structure

Create this directory structure. The files must be at the ZIP root, not
nested under an additional `employee-management` directory.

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

### 10.2 Python dependencies

`requirements.txt`:

``` text
Flask==3.1.1
gunicorn==23.0.0
pymssql==2.3.7
```

### 10.3 Startup command

`startup.txt`:

``` text
gunicorn --bind=0.0.0.0 --timeout 600 app:app
```

### 10.4 Database connection configuration

The application reads these settings from App Service Application
settings:

  Setting              Value
  -------------------- ------------------------------------------
  `DB_SERVER`          `<SQL_SERVER_NAME>.database.windows.net`
  `DB_NAME`            `AppServiceDB`
  `DB_USER`            `<SQL_ADMIN_USERNAME_OR_APP_LOGIN>`
  `DB_PASSWORD`        Set securely in App Service
  `DB_PORT`            `1433`
  `FLASK_SECRET_KEY`   A long random secret

The original SQL server FQDN was:

``` text
sqlserver-lab-rajiv.database.windows.net
```

**Security recommendation:** For a production application, create a
dedicated least-privilege SQL login/user for the application rather than
using the SQL server administrator account. Keep credentials in App
Service settings or Key Vault; never put them in the application source,
ZIP file, Git repository, or this guide.

### 10.5 Important application-code compatibility note

During the original deployment, the application initially used
`encrypt=True` in the `pymssql.connect()` call. The installed driver
rejected that keyword with:

``` text
connect() got an unexpected keyword argument 'encrypt'
```

The deployed source was then changed to the `encryption="require"`
argument and the application subsequently passed the `/health` database
connection test. Preserve the exact working `app.py` from the final
deployment package. If rebuilding the code or changing the `pymssql`
version, verify the supported connection parameters for that exact
driver version rather than copying the rejected `encrypt=True` argument.

### 10.6 SQL table expected by the application

The application expects this exact table and column naming:

-   Schema: `dbo`
-   Table: `Employees`
-   `EmployeeID` --- integer
-   `EmployeeName` --- varchar
-   `Department` --- varchar
-   `Salary` --- integer

## 11. Create the database table using SSMS

### 11.1 Connect SSMS to Azure SQL

In SSMS:

1.  Open **Connect → Database Engine**.
2.  Server name: `<SQL_SERVER_NAME>.database.windows.net` (for this lab:
    `sqlserver-lab-rajiv.database.windows.net`).
3.  Authentication: SQL Server Authentication (or the authentication
    method configured for your SQL server).
4.  Enter the SQL administrator login and password.
5.  In **Options → Connect to database**, choose `AppServiceDB` if
    available.
6.  Select **Connect**.

If public network access is disabled, connect from a VM in the VNet or
through an approved VPN/ExpressRoute private path. A normal workstation
on the public internet will not reach the private endpoint merely
because the DNS record exists inside the VNet.

### 11.2 Create `dbo.Employees`

Run this script in a new query window connected to `AppServiceDB`:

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

**Important:** In the original lab, `EmployeeID` was not an `IDENTITY`
column. The Flask application calculates the next ID using
`MAX(EmployeeID) + 1` while holding a table lock. Do not change this
column to `IDENTITY` unless you also update the application insert
logic.

### 11.3 Insert sample rows

If starting with an empty table, run:

``` sql
INSERT INTO dbo.Employees (EmployeeID, EmployeeName, Department, Salary)
VALUES
(1, 'Aarav Sharma', 'IT', 45000),
(2, 'Priya Verma', 'HR', 35000),
(3, 'Rahul Singh', 'Finance', 35000);
GO
```

These are sample records for a fresh lab. If the original three records
already exist, do not run the insert again.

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

The completed original lab dashboard displayed 3 employees, 3
departments, monthly payroll ₹115,000, and average salary ₹38,333. Your
values depend on the rows in your table.

## 12. Configure App Service application settings

Set non-secret settings:

``` bash
az webapp config appsettings set --resource-group "$RG" --name "$WEBAPP" --settings DB_SERVER="$SQLSERVER.database.windows.net" DB_NAME="$DB" DB_PORT="1433" DB_USER="<SQL_ADMIN_USERNAME>" SCM_DO_BUILD_DURING_DEPLOYMENT="true"
```

Set the password securely. In PowerShell:

``` powershell
$secure = Read-Host "Enter SQL password" -AsSecureString
$DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secure).Password
az webapp config appsettings set --resource-group RG-AppService-Lab --name ASP-App-Lab --settings DB_PASSWORD="$DB_PASSWORD"
Remove-Variable DB_PASSWORD,secure
```

Generate and set a Flask secret key:

``` powershell
$secret = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
az webapp config appsettings set --resource-group RG-AppService-Lab --name ASP-App-Lab --settings FLASK_SECRET_KEY="$secret"
Remove-Variable secret
```

Set Python runtime and startup command:

``` bash
az webapp config set --resource-group "$RG" --name "$WEBAPP" --linux-fx-version "PYTHON|3.12"
az webapp config set --resource-group "$RG" --name "$WEBAPP" --startup-file "gunicorn --bind=0.0.0.0 --timeout 600 app:app"
```

Restart the Web App:

``` bash
az webapp restart --resource-group "$RG" --name "$WEBAPP"
```

Verify application setting names (this displays names, not secret
values):

``` bash
az webapp config appsettings list --resource-group "$RG" --name "$WEBAPP" --query "[].name" --output table
```

Expected names include:

``` text
DB_SERVER
DB_NAME
DB_USER
DB_PASSWORD
DB_PORT
FLASK_SECRET_KEY
SCM_DO_BUILD_DURING_DEPLOYMENT
```

Do not paste the output of a command that reveals secret values into
tickets, chat, or screenshots.

## 13. Build the deployment ZIP correctly (PowerShell)

From the parent directory that contains the `employee-management`
folder:

``` powershell
Compress-Archive -Path .\employee-management\* -DestinationPath .\employee-management-final.zip -Force
```

Verify the ZIP contents by extracting to a temporary folder:

``` powershell
Remove-Item .\zip-test -Recurse -Force -ErrorAction SilentlyContinue
Expand-Archive -Path .\employee-management-final.zip -DestinationPath .\zip-test -Force
Get-ChildItem .\zip-test -Recurse
```

The extracted ZIP root must show `app.py`, `requirements.txt`,
`startup.txt`, `templates`, and `static`. It must **not** show an extra
`employee-management` folder containing all application files.

## 14. Deploy the ZIP to Azure App Service

Run from the directory containing `employee-management-final.zip`:

``` powershell
az webapp deploy --resource-group RG-AppService-Lab --name ASP-App-Lab --src-path .\employee-management-final.zip --type zip
```

For Linux Python apps, dependency installation/build automation must be
enabled. Confirm:

``` bash
az webapp config appsettings list --resource-group "$RG" --name "$WEBAPP" --query "[?name=='SCM_DO_BUILD_DURING_DEPLOYMENT'].{name:name,value:value}" --output table
```

If the deployment command reports that the build succeeded but the site
is still starting, inspect logs before deploying again.

Check deployment history:

``` bash
az webapp log deployment list --resource-group "$RG" --name "$WEBAPP" --output table
```

View live application logs:

``` bash
az webapp log config --resource-group "$RG" --name "$WEBAPP" --application-logging filesystem --level information
az webapp log tail --resource-group "$RG" --name "$WEBAPP"
```

If needed, open an SSH session:

``` bash
az webapp ssh --resource-group "$RG" --name "$WEBAPP"
```

Inside the App Service SSH session, install network tools if `nslookup`
is unavailable:

``` bash
install-nettools
```

## 15. Validate the application

Get the assigned hostname:

``` bash
az webapp show --resource-group "$RG" --name "$WEBAPP" --query defaultHostName --output tsv
```

Open these URLs, replacing `<DEFAULT_HOSTNAME>` with the exact output:

``` text
https://<DEFAULT_HOSTNAME>/
https://<DEFAULT_HOSTNAME>/employees
https://<DEFAULT_HOSTNAME>/health
```

Expected health response:

``` json
{"database":"AppServiceDB","status":"connected"}
```

Expected dashboard behavior:

-   A green database-connected status.
-   Employee count and department count based on the SQL table.
-   Payroll and average salary calculated from the table.
-   Recently added employee records visible.
-   Employees page lists the SQL records.
-   Add Employee form inserts a new row into `dbo.Employees`.

### 15.1 Test an insert end to end

1.  Open the dashboard.
2.  Select **Employees** or **Add employee**.
3.  Add a test employee with a name, department, and whole-number
    salary.
4.  Submit the form.
5.  Confirm the new row appears in the employees list and dashboard.
6.  In SSMS, run:

``` sql
SELECT TOP (10) EmployeeID, EmployeeName, Department, Salary
FROM dbo.Employees
ORDER BY EmployeeID DESC;
```

This verifies the complete write path from browser → App Service → Flask
→ SQL Private Endpoint → Azure SQL.

## 16. Verify that SQL traffic uses the Private Endpoint

A successful `/health` response alone does not prove Private Endpoint
routing. Perform all checks below.

### 16.1 Check DNS from inside the App Service

Start SSH:

``` bash
az webapp ssh --resource-group RG-AppService-Lab --name ASP-App-Lab
```

Inside the SSH shell:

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

`10.0.2.4` was the private endpoint IP in the completed lab. In a new
build, compare the returned address with the IP assigned to your SQL
Private Endpoint.

### 16.2 Confirm the Private Endpoint IP in Azure

``` bash
az network private-endpoint show --resource-group RG-AppService-Lab --name pe-sql-lab --query "customDnsConfigs[].ipAddresses[]" --output tsv
```

The IP should match the address returned by `nslookup`.

### 16.3 Confirm SQL public network access is disabled

``` bash
az sql server show --resource-group RG-AppService-Lab --name sqlserver-lab-rajiv --query publicNetworkAccess --output tsv
```

Expected:

``` text
Disabled
```

If public access must remain enabled for a temporary SSMS setup, a
private DNS answer alone does not prove all application traffic is
private. Complete the private-only verification after removing public
access and confirming the app still connects.

### 16.4 Final private connectivity test

With SQL public network access disabled:

1.  Restart or refresh the App Service.
2.  Open `/health`.
3.  Confirm it still returns
    `{"database":"AppServiceDB","status":"connected"}`.
4.  Confirm `nslookup` resolves the SQL FQDN to the Private Endpoint IP.

When the SQL public endpoint is disabled, the app continues to connect,
and DNS resolves to the private endpoint IP, the evidence supports that
App Service is using the SQL Private Endpoint.

## 17. Troubleshooting guide

  ---------------------------------------------------------------------------------------------------------------------------
  Symptom                                                    Likely cause            What to check / fix
  ---------------------------------------------------------- ----------------------- ----------------------------------------
  Azure default Python welcome page appears                  App package not         Inspect ZIP contents. `app.py` must be
                                                             deployed to the         at ZIP root, not inside an extra nested
                                                             expected root           folder.

  `ModuleNotFoundError: No module named 'app'`               Gunicorn cannot find    Check ZIP root and startup command
                                                             `app.py`                `app:app`.

  Dependency installation fails                              Python/package          Confirm Python 3.12, `requirements.txt`,
                                                             compatibility or build  and
                                                             issue                   `SCM_DO_BUILD_DURING_DEPLOYMENT=true`;
                                                                                     inspect deployment logs.

  `Starting the site...` takes a long time                   Startup process or      Use `az webapp log tail`; do not
                                                             worker may be failing   repeatedly redeploy without reading
                                                                                     logs.

  `Database credentials are not configured...`               `DB_USER` or            Check application setting names and
                                                             `DB_PASSWORD` missing   re-enter the password securely.

  `connect() got an unexpected keyword argument 'encrypt'`   Unsupported parameter   Remove the rejected `encrypt=True`;
                                                             for the installed       preserve and test the working connection
                                                             `pymssql` version       code from the final deployment.

  SQL hostname resolves to public IP                         Private DNS zone/link/A Check the Private DNS A record, VNet
                                                             record or VNet          link, VNet Integration, and DNS result
                                                             integration issue       from App Service SSH.

  SQL connection times out                                   Private endpoint        Check PE state, subnet routing/security,
                                                             approval, route, DNS,   private DNS resolution, and SQL
                                                             NSG/UDR, or SQL network networking.
                                                             configuration           

  SSMS cannot connect after disabling public access          Workstation is outside  Use a VNet-connected VM or approved
                                                             the private network     VPN/ExpressRoute path, or a controlled
                                                                                     temporary public rule for setup.

  `Employees` table not found                                Wrong                   Confirm SSMS is connected to
                                                             database/schema/table   `AppServiceDB` and table is
                                                             name                    `dbo.Employees`.

  Employee insert fails with duplicate ID                    ID allocation or        Keep the locking logic aligned with the
                                                             concurrent insert issue non-IDENTITY table design; inspect the
                                                                                     SQL error and table definition.
  ---------------------------------------------------------------------------------------------------------------------------

Useful commands:

``` bash
az webapp show --resource-group RG-AppService-Lab --name ASP-App-Lab --query "{state:state,host:defaultHostName}" --output json
az webapp log deployment list --resource-group RG-AppService-Lab --name ASP-App-Lab --output table
az webapp log tail --resource-group RG-AppService-Lab --name ASP-App-Lab
az webapp vnet-integration list --resource-group RG-AppService-Lab --name ASP-App-Lab --output json
az network private-endpoint show --resource-group RG-AppService-Lab --name pe-sql-lab --output json
az network private-dns record-set a show --resource-group RG-AppService-Lab --zone-name privatelink.database.windows.net --name sqlserver-lab-rajiv --output json
```

## 18. Security and cleanup checklist

Before treating this as more than a lab:

-   Use a dedicated SQL application user with only the permissions it
    needs.
-   Rotate any SQL password that was shared during troubleshooting.
-   Keep passwords and Flask secret keys out of Git, ZIP files, and
    documentation.
-   Prefer Azure Key Vault references for production secrets.
-   Keep SQL public network access disabled when private-only access is
    the requirement.
-   Restrict App Service inbound access separately if the website itself
    should not be public.
-   Consider HTTPS-only and authentication for the web application.
-   Review App Service logs before sharing them; they may contain
    sensitive details.
-   Configure backups, monitoring, alerts, and cost controls.

To delete the entire lab when finished (this permanently deletes all
resources in the resource group):

``` bash
az group delete --name RG-AppService-Lab --yes --no-wait
```

Do not run the delete command unless you intend to remove the entire
lab.

------------------------------------------------------------------------

## 19. Final project completion checklist

-   [ ] Resource group created.
-   [ ] VNet created.
-   [ ] Two separate subnets created.
-   [ ] App Service subnet delegated to `Microsoft.Web/serverFarms`.
-   [ ] Azure SQL logical server deployed.
-   [ ] `AppServiceDB` database created.
-   [ ] `dbo.Employees` table created with the expected columns.
-   [ ] Sample employee records inserted and verified through SSMS.
-   [ ] SQL Private Endpoint created and approved.
-   [ ] Private DNS zone created and linked to the VNet.
-   [ ] SQL hostname resolves to the Private Endpoint IP from App
    Service.
-   [ ] Linux App Service Plan and Python 3.12 Web App created.
-   [ ] App Service VNet Integration configured.
-   [ ] App settings configured securely.
-   [ ] Flask application ZIP built with the correct root structure.
-   [ ] ZIP deployed successfully.
-   [ ] Gunicorn starts and Flask worker boots.
-   [ ] `/health` returns `status: connected`.
-   [ ] Dashboard displays SQL records and statistics.
-   [ ] Employee insert works and the new row is visible in SSMS.
-   [ ] SQL public network access is disabled for final private-only
    verification.
-   [ ] Application still connects while SQL public access is disabled.

**Project outcome:** A Linux Python Flask application hosted on Azure
App Service reads and writes employee records in Azure SQL Database over
a VNet-integrated path to an approved SQL Private Endpoint, with Private
DNS resolving the SQL server FQDN to its private IP.
