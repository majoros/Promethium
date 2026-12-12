---
title: "D424 - Software Capstone"
subtitle: "Task 2"
header-includes: |
  \usepackage{pdflscape}
include-before: |
  ```{=latex}
  \vspace*{1cm}
  \begin{center}
  ```

  ![](images/wgu_seal.png){width=2.4in}

  ```{=latex}
  \end{center}
  \vspace*{2cm}
  \begin{center}
  \begin{tabular}{rl}
  \textbf{Capstone Proposal Project Name:} & Promethium: Heating Oil Delivery Management System \\[6pt]
  \textbf{Student Name:} & Chris Majoros \\
  \end{tabular}
  \end{center}
  \newpage
  ```
---

\newpage

# Business Problem

## The Customer

The customer is Northfield Fuel, a fictional family-owned heating oil distributor that
has served a cluster of rural towns in the Hudson Valley region of New York for
thirty-one years. The company delivers heating oil to roughly 2,400 residential
accounts and 60 commercial accounts, including restaurants, a school district and
several small apartment buildings. It operates four delivery trucks with capacities
between 1,500 and 3,000 gallons, and it employs eleven people: the owner, an office
manager, two dispatchers, five drivers and two seasonal helpers. The office runs on
two Windows laptops, a shared printer and a consumer-grade internet connection. There
is no server, no in-house IT staff and no existing line-of-business software beyond
spreadsheets and an accounting package used only for year-end taxes.

The key players in the setting are the owner, who wants visibility into the business
and is the final decision maker; the office manager, who handles billing and
collections and will act as the product owner for this project; the dispatchers, who
take phone orders and plan each day's routes; and the drivers, who deliver the oil and
record what they pumped. The company's mission is to keep its customers warm through
the heating season with reliable, fairly priced deliveries and the kind of personal
service a national distributor cannot offer.

In the short term the company wants to stop losing orders and to invoice every delivery
on the day it happens. In the long term it wants to grow to about 3,500 accounts over
five years by absorbing two smaller competitors whose owners are retiring, and it
cannot do that on paper tickets and a spreadsheet. The owner has also said that any new
system must be usable by a dispatcher with no technical background and must be
reachable from a driver's phone.

## Business Case

Northfield Fuel runs its daily operations on a mix of paper delivery tickets, a shared
spreadsheet and the memory of the office staff. Customer contact details, delivery
addresses, tank sizes and special delivery instructions live in different places, so a
customer with two tanks at two addresses is often recorded as two different customers,
or as one customer with the second address scribbled in a notes column. Orders are
phoned in and written on tickets, and the dispatcher has no reliable way to see which
orders are pending, which are scheduled, which are on a truck right now and which have
been delivered. Orders are occasionally lost, double-booked or assigned to a truck that
cannot carry the requested volume.

The most expensive symptom is the run-out. Without any usage projection the office
cannot see which customers are likely to run dry, so a run-out generates an emergency
delivery that disrupts the day's route, often requires a technician to restart the
burner, and damages the relationship with a customer who was left without heat.
Billing is slow and inconsistent as well. Invoices are typed up days after a delivery
from a driver's handwritten gallon count, payment terms differ between residential and
commercial accounts but are applied from memory, and unpaid balances are tracked by
hand and frequently missed. Finally, the owner cannot answer basic questions such as
gallons delivered last month, gallons per driver, outstanding receivables or how many
emergency deliveries occurred this season without an afternoon of spreadsheet work.

There are commercial fuel-distribution suites on the market, but they are built for
distributors with dozens of trucks and tens of thousands of accounts. Their licensing
starts in the tens of thousands of dollars per year, they require dedicated hardware or
an IT contractor to maintain, and most of their modules, such as propane cylinder
exchange, wholesale rack pricing and fleet telematics, are irrelevant to a company of
this size. The low end of the market consists of generic invoicing tools that know
nothing about tanks, trucks, drivers or oil usage. There is a gap between those two
options for a small distributor that needs the heating-oil-specific workflow without
the enterprise price, and Promethium is designed to fill that gap.

Promethium will solve these problems by holding customers, tanks, trucks, drivers,
orders, invoices and payments in one system with one set of rules. Every order will
move through an enforced lifecycle, every assignment will be validated against the
driver's license and the truck's capacity, every delivery will produce an invoice the
same day from the gallons actually pumped, and every tank's usage estimate will feed a
report of customers due for refill before they run out. The owner will get the
reports that take an afternoon today in a few seconds.

## Fulfillment

Promethium is a full-stack web application. Dispatchers and the office manager will use
it from a browser on the office laptops, drivers will use the same application from the
browser on their phones, and the owner will use it from wherever they happen to be. The
interface is a React single-page application with a navigation bar that shows only the
areas the signed-in role is allowed to use. Behind it is a REST API written in Python
with FastAPI, which enforces all of the business rules and stores data in a PostgreSQL
database. The application does not interface with any external system in its first
release. Customer, truck and driver data will be loaded once from the existing
spreadsheet through an import script during deployment.

The customer area lets a dispatcher search customers by name, address or town and open a
customer record that shows contact details, billing address, account type and notes.
Each customer owns one or more tanks, and each tank carries its own delivery address,
capacity, delivery instructions, estimated daily usage and last delivery date, so a
customer with a house and a rental cottage is one account with two tanks. Residential
and commercial customers follow different rules. Commercial accounts carry a business
name, optional tax identifier, negotiated payment terms, a purchase order requirement
and a per-gallon volume discount, while residential accounts use the posted price and
standard terms.

The order area is the heart of the system. A dispatcher creates an order for a customer
and tank, chooses an order type and enters the requested gallons and the posted price.
The three order types share a common rule set but behave differently. Automatic orders
are scheduled by the office from usage projections and the driver fills the tank to
capacity. Will-call orders deliver the specific quantity the customer asked for.
Emergency orders are for customers who have run out, they jump to the front of the
day's route and they carry a per-gallon surcharge that is applied automatically. Every
order moves through an enforced lifecycle of Pending, Scheduled, Dispatched, Delivered
and Cancelled, and the system rejects any illegal transition, such as reopening a
delivered order. When the dispatcher schedules an order the system confirms that the
assigned user is an active driver whose license is valid on the delivery date and that
the assigned truck can carry the requested gallons. The dispatcher board shows all open
orders grouped by status and can be filtered by date, driver and town so the day's
route can be planned at a glance.

The driver area is a simplified mobile view. A driver signs in and sees only the orders
assigned to them for the day, in route order, with the delivery address, tank location,
delivery instructions and a button to open the address in a map application. When the
delivery is done the driver enters the gallons actually pumped and any notes, and the
system marks the order delivered, updates the tank's last delivery date and generates
the invoice.

The billing area is used by the office manager. Invoices are generated automatically
from delivered orders using the delivered quantity, the posted price, the order-type
surcharge and the customer-type adjustment, with a due date calculated from the
customer's own payment terms. The office manager records payments by cash, check,
credit card or ACH against an invoice, and the invoice status of Open, Partial, Paid or
Void is derived from the payments on file. An invoice can be voided with a reason, and
the system refuses payments that exceed the balance due.

The reports area answers the owner's questions. It provides deliveries by period with
total gallons and revenue, gallons delivered per driver, outstanding balances by
customer with overdue invoices highlighted, and customers due for refill based on each
tank's capacity, usage estimate and last delivery date. Each report can be filtered by
date range and exported as a CSV file.

Finally, the administration area lets the owner and office manager manage user accounts
and roles, trucks, and the posted price per gallon. Access is controlled by three roles.
Administrators can do everything. Dispatchers manage customers, tanks and orders and can
view reports. Drivers can see and complete only their own assigned orders. Every request
to the API is authenticated and authorized against these roles, so a driver's phone
cannot reach customer billing data even if the address of the endpoint is known.

# SDLC Methodology

Promethium will be built with an Agile methodology based on Scrum. Agile is an
iterative and incremental approach in which the work is divided into short, fixed-length
sprints, each of which ends with a working increment of the product that the customer
can see and react to. Requirements are held in a prioritized product backlog that the
product owner can reorder between sprints, and the team holds a short planning session
at the start of each sprint, a review with the customer at the end, and a retrospective
to improve its own process. For this project the sprints are two weeks long, and the
sprints are wrapped in a light set of phases so that the data model and the
architecture are agreed before code accumulates on top of them and so that testing,
deployment and handoff have clear exit points.

Agile fits this project for three reasons. First, the customer is small and available.
The office manager can attend a review every two weeks and react to real screens and
real sample data, which is how requirements are most reliably refined for a business
that has never had a system of record before. Second, the team is small, so heavy
up-front documentation and formal phase gates would add overhead without adding
control, while a visible backlog, a sprint goal and a short review each sprint give the
right amount of structure. Third, the scope is well bounded but the details are not.
The entities and workflows are clear, but the exact pricing rules, the report layouts
and the wording of validation messages are not, and iteration lets those details settle
while the stable core is built first. The phases are described below, and the
deliverables they produce are described in the next section.

**Phase 1: Planning.** In this phase the project lead and the product owner agree on
the problem, the users, the goals and the boundaries of the first release. The project
lead interviews the owner, the office manager, a dispatcher and a driver, observes a
morning of dispatching, and writes the business requirements document and the project
plan. The output of this phase is a shared understanding of what problem the software
solves and a prioritized product backlog of user stories.

**Phase 2: Requirements Analysis.** In this phase the project lead and the developer
turn the backlog into a software requirements specification. Each user story receives
acceptance criteria written in the customer's language, the business rules for order
types, customer types, pricing, payment terms and status transitions are written down
and confirmed with the office manager, and the non-functional requirements for
security, performance on a phone and data retention are captured. The product owner
signs off on the specification before design begins.

**Phase 3: Design.** In this phase the user interface designer produces wireframes and
high-fidelity mockups for each role's screens, and the developer produces the UML class
diagram, the entity-relationship diagram and the architecture document that defines the
layered design of routes, managers, data access, models and schemas. The quality
assurance tester writes the test plan in this phase so that testing is designed
alongside the system rather than after it. The product owner approves the mockups,
which is the dependency that allows construction to begin.

**Phase 4: Construction.** This phase consists of three two-week sprints. Sprint 1
builds the foundation and the core entity services for users, customers, tanks and
trucks, including the database migrations and the first version of the dispatcher
screens. Sprint 2 builds the order lifecycle, the driver and truck validation, delivery
recording, invoice generation and payments. Sprint 3 builds authentication and
role-based authorization, the driver's mobile view, the four reports and the
administration screens. Each sprint produces working, unit-tested code merged to the
main branch, updated API documentation and a sprint review with the product owner, and
each ends with a retrospective whose action items feed the next sprint.

**Phase 5: Testing.** In this phase the quality assurance tester executes the full
system and regression test suites against a staging environment, the developer fixes
the defects found, and the project lead runs user acceptance testing with the product
owner and three pilot users, one per role. The phase ends when the exit criteria
described in the validation and verification section are met and the product owner
signs the acceptance form.

**Phase 6: Deployment.** In this phase the operations engineer provisions the
production environment, the database administrator deploys and secures the database,
the application is released, the existing customer data is imported, and the
post-deployment checks are run. This phase is described in detail in the deployment
plan.

**Phase 7: Maintenance.** In this phase the technical writer finalizes the user guides,
the project lead trains the staff, and the team supports the application through a
thirty-day warranty period during which defects are fixed at no charge. After the
warranty period the application moves to a support agreement under which monitoring
continues, backups are verified monthly and enhancements are planned from the backlog.

# Deliverables

The deliverables of this project fall into two groups. Project deliverables are the
artifacts produced to plan, control and support the work, and they belong to the
project lead. Product deliverables are the artifacts handed to Northfield Fuel as part
of the finished product. Each deliverable below names the role responsible for it, what
it is, the phase in which it is produced and what it is used for.

## Project Deliverables

The **business requirements document** is written by the project lead during the
Planning phase. It describes the customer, the problem, the goals of the first release,
the users and their roles, and what is explicitly out of scope. It is used by everyone
on the team as the statement of why the project exists, and it is the dependency for
the requirements analysis phase. An example is the paragraph in the document that
defines a run-out, explains what it costs the company and sets the goal of reducing
emergency deliveries.

The **project plan and timeline** is written by the project lead during the Planning
phase and maintained for the life of the project. It contains the phases, milestones,
dates, dependencies and resource assignments shown in the project timeline section of
this proposal, and it is used in the weekly status meeting with the owner to track
progress and to decide how to respond to slippage.

The **product backlog** is created by the project lead during the Planning phase and
maintained with the product owner throughout Construction. It is the ordered list of
user stories with acceptance criteria, and it is used in sprint planning to choose what
to build next. An example story is "As a dispatcher, I want to see which tanks are due
for refill in the next seven days so that I can schedule automatic deliveries before
the customer runs out," with acceptance criteria that name the fields on the report and
how the due date is calculated.

The **software requirements specification** is written by the project lead with the
developer during the Requirements Analysis phase. It records the business rules, the
data each entity must hold, the status transitions each order may make, and the
non-functional requirements, and it is the source against which the test plan and the
traceability matrix are written.

The **test plan** is written by the quality assurance tester during the Design phase.
It lists the types of testing to be performed, the environments they run in, the entry
and exit criteria for each, the roles responsible, and the defect severity scale, and
it is used to run the Testing phase. The **requirements traceability matrix** is a
companion spreadsheet maintained by the quality assurance tester that maps every user
story to the automated tests and acceptance scenarios that prove it, and it is used at
the end of Testing to show that nothing was left unverified.

The **sprint review notes and retrospective action items** are recorded by the project
lead at the end of each sprint during Construction. They capture the product owner's
feedback on the increment and the team's own process improvements, and they are used to
adjust the backlog and the way the next sprint is run.

The **test results and defect log** are produced by the quality assurance tester during
Construction and Testing. They consist of the automated test reports with coverage, the
user acceptance test scripts with their recorded outcomes, and the defect log with
severity, root cause and resolution for every issue found. They are used to decide when
testing is complete and are summarized in the final test report handed to the customer.

## Product Deliverables

The **wireframes and high-fidelity mockups** are produced by the user interface designer
during the Design phase. The wireframes are low-fidelity layouts of each screen for each
role, and the mockups are pixel-accurate designs of the dispatcher board, the driver's
delivery screen, the customer record and the reports. They are presented to the product
owner for approval so that the look and flow of the application are agreed before it is
built, and the developer builds the React components from them.

The **UML class diagram and entity-relationship diagram** are produced by the developer
during the Design phase. The class diagram shows the domain classes, their inheritance
such as the order-type and customer-type rule hierarchies, and the mixins that provide
primary keys, timestamps and the enabled flag. The entity-relationship diagram shows the
seven database tables and their relationships. Both are delivered in the technical
documentation and are used by the customer's future developers or support contractor to
understand the system.

The **source code repository** is produced by the developer throughout Construction and
is delivered at the end of Deployment. It is a Git repository containing the FastAPI
back end, the React front end, the Alembic database migrations, the automated tests, the
Docker build files and the deployment scripts, tagged with the release version. It is the
product itself, and ownership transfers to Northfield Fuel at handoff.

The **deployed application** is produced by the operations engineer and the developer
during the Deployment phase. It is the running production instance of Promethium,
reachable over HTTPS at the company's domain, with the customer, tank, truck and driver
data imported and the user accounts created. It is used daily by every member of the
office and driving staff.

The **technical documentation** is produced by the developer and the technical writer
during Construction and finalized in Maintenance. It contains the architecture
description, the data model, the generated API reference, the environment configuration
reference, the deployment runbook and the backup and recovery procedure. It lives in the
docs folder of the repository and is used by whoever operates or extends the system.

The **user guides** are produced by the technical writer during the Maintenance phase
with input from the pilot users. There is one guide per role, written as a short
illustrated PDF, covering the tasks that role performs every day. They are linked from
the Help menu inside the application and stored on the company's shared drive, and they
are used in staff training and as a reference afterward.

The **final test report** is produced by the quality assurance tester at the end of the
Testing phase. It consolidates the last automated test run, the coverage report, the
defect log with resolutions, the traceability matrix and the signed user acceptance
summary into one document, and it is delivered to the owner as the evidence that the
application was verified before it went live.

# Deployment Plan and Outcomes

This section describes how the finished application will be put into production and
supported there. It is not a description of how the application is built. The
deployment is planned for the three business days following the product owner's
acceptance sign-off, and it is performed by the operations engineer, the database
administrator and the developer, with the project lead coordinating and the office
manager available to confirm the imported data. Deployment cannot begin until user
acceptance testing is complete, because the release that is deployed must be exactly
the build that the customer accepted.

**Pre-deployment.** Before anything is released, the operations engineer provisions the
production environment. Promethium runs on a single Linux virtual machine from a cloud
provider, sized at two virtual CPUs and four gigabytes of memory, with Docker installed
to run the application container, and a managed PostgreSQL 17 instance from the same
provider so that patching, storage and automated snapshots are the provider's
responsibility rather than the customer's. A staging environment of the same shape but
smaller size already exists from the Testing phase, and the same deployment scripts are
used for both so that production is never the first place a step is tried. The
operations engineer registers the company's domain name, points it at the virtual
machine, and configures a reverse proxy that obtains and renews a TLS certificate from
Let's Encrypt automatically, so all traffic to the application is encrypted. The
firewall on the virtual machine allows only HTTPS from the internet and SSH from the
operations engineer's address, and the database accepts connections only from the
application server's private address. The database administrator creates the production
database and an application role with the minimum privileges the application needs, and
stores its credentials, the application's secret key and the environment settings in a
protected environment file on the server that only the service account can read.

**Deployment.** The developer builds the production Docker image from the release tag
in the source repository. The image contains the FastAPI application, the compiled
React front end served as static files, and the Alembic migrations. The operations
engineer pulls the image onto the server and runs the release script, which applies the
database migrations to bring the schema to the current version, starts the application
container behind the reverse proxy, and checks the health endpoint. The database
administrator then runs the one-time import script, which loads the customers, tanks,
trucks and drivers from the office spreadsheet, and the office manager reviews a sample
of the imported records on screen to confirm that names, addresses and tank sizes are
correct. The administrator creates the first administrator account for the office
manager, who then creates the remaining user accounts for the dispatchers and drivers
and sets their roles. No sample or test data from the development environment is
present in production at any point.

**Post-deployment validation.** As soon as the application is running, the quality
assurance tester executes the production smoke test. This is a short scripted pass that
signs in as each of the three roles, confirms that each sees only its own navigation,
looks up an imported customer, creates a test order and walks it through scheduling,
dispatch, delivery, invoicing and payment, and then voids the test invoice and cancels
the test records so that no artificial transaction remains. The automated end-to-end
suite is also run against production in read-only mode. If any step of the smoke test
fails, the release script's rollback procedure restores the previous image and, if a
migration was involved, downgrades the schema one revision, and the defect is handled
through the normal process before the deployment is attempted again. Deployment is
declared complete when the smoke test passes and the office manager confirms the
imported data.

**Monitoring, backups and recovery.** The application logs every request and every
error to files on the server with daily rotation and thirty-day retention, and errors
above a threshold trigger an email to the operations engineer. An external uptime
monitor checks the health endpoint every minute and alerts by text message if it fails
twice in a row. The managed database takes an automated snapshot every night and
retains fourteen days of snapshots, and the operations engineer performs a restore test
to the staging environment once a month to prove the backups are usable. The recovery
plan has two paths. If the application server fails, a new virtual machine is
provisioned from the deployment scripts and the same image is started against the
unchanged database, with a recovery time objective of four hours. If the database is
corrupted, the most recent snapshot is restored, with a recovery point objective of
twenty-four hours, which the owner has accepted because the paper delivery tickets the
drivers still carry allow a day's deliveries to be re-entered.

**Supporting items.** Three things support the application after it is live. The user
guides, one for each role, are short illustrated PDF documents written by the technical
writer. They are linked from the Help menu inside the application and stored on the
company's shared drive, and they are used by the dispatchers, drivers and the office
manager both during training and as a day-to-day reference. The technical
documentation, written by the developer and the technical writer, lives in the docs
folder of the source repository and covers the architecture, the data model, the API
reference, the configuration settings, the deployment runbook and the backup and
recovery procedure. It is used by the operations engineer during the support period and
by any developer the company hires to extend the system later. The technical support
process gives the staff a single support email address and a phone number that reach
the project lead. During the thirty-day warranty period after deployment, defects are
fixed at no charge and questions are answered the same business day. After the warranty
period the company moves to a monthly support agreement under which the operations
engineer continues monitoring and backup verification, defects are fixed within agreed
response times by severity, and enhancement requests are added to the backlog and
scheduled quarterly. The project lead also delivers two live training sessions in the
week after deployment, one for the office staff and one for the drivers, and records
them for staff hired later.

**Deployment outcomes.** The expected deployment outcome is a full-stack web application
consisting of a REST API written in Python 3.15 with FastAPI, using asynchronous
SQLAlchemy and Alembic over a PostgreSQL 17 database, and a React 19 single-page
front end written in TypeScript and built with Vite, all packaged in a single Docker
image and served over HTTPS from a cloud-hosted Linux server. The application is for
the staff of a small heating oil distributor. Dispatchers and the office manager access
it through a web browser on the office laptops, drivers access it through the browser
on their phones, and the owner accesses it from any device. Once deployed it is used to
look up customers and their tanks, to create, schedule, dispatch and complete delivery
orders with validated driver and truck assignments, to generate invoices automatically
from delivered gallons and record payments against them, to see which customers are due
for refill before they run out, and to run reports on deliveries, driver output and
receivables. It replaces the paper tickets and the shared spreadsheet that the company
runs on today.

The specific outcomes expected from the deployment are as follows. The fully functional
application will be available to all staff within three business days of the start of
deployment, with all existing customer, tank, truck and driver data imported. Every
delivery completed after go-live will have its invoice generated on the same day,
compared with a lag of several days today. Within the first full heating season, the
number of emergency run-out deliveries will fall by at least twenty-five percent because
automatic deliveries are scheduled from the refill report. The owner will be able to
produce the deliveries, driver and receivables reports in under one minute instead of
an afternoon. Staff feedback collected at the end of the warranty period will show that
every dispatcher and driver uses the application for their daily work without falling
back to paper, and the support log will show no open critical or major defects.

# Project Timeline

The project begins on January 4, 2027, and the application is deployed on March 19,
2027, with training and the start of the warranty period in the following week. Dates
are inclusive and durations are given in business days. The dependencies column names
the deliverable that must be complete before a task can start, and the description
column explains the work and any further prerequisites.

```{=latex}
\begin{landscape}
\small
```

| Phase | Milestone / Task | Resources | Dependencies | Deliverable | Description | Dates w/ Duration |
|---|---|---|---|---|---|---|
| Planning | Define scope, goals and roles | Project Lead, Product Owner | None | Business requirements document, project plan, initial product backlog | Interview the owner, office manager, a dispatcher and a driver, observe a morning of dispatching, and write the problem statement, goals, roles and out-of-scope list. | 1/4/2027 - 1/8/2027, 5 days |
| Requirements Analysis | Write and confirm requirements | Project Lead, Developer, Product Owner | Business requirements document | Software requirements specification, user stories with acceptance criteria | Turn the backlog into stories with acceptance criteria, document the business rules for order types, customer types, pricing, terms and status transitions, and obtain the product owner's sign-off. | 1/11/2027 - 1/15/2027, 5 days |
| Design | Design the interface, data model and architecture | UI/UX Designer, Developer, QA Tester | Approved software requirements specification | Wireframes, high-fidelity mockups, UML class diagram, entity-relationship diagram, architecture document, test plan | Design each role's screens and obtain mockup approval, define the seven tables and the layered architecture, and write the test plan so testing is designed with the system. | 1/18/2027 - 1/22/2027, 5 days |
| Construction | Sprint 1: foundation and core entities | Developer, Project Lead, Product Owner | Approved mockups and architecture document | Working increment with users, customers, tanks and trucks; database migrations; unit and API tests; sprint review notes | Build the configuration, database engine, models, schemas, data access and managers, the REST endpoints and search for the core entities, the first dispatcher screens, and the development container. | 1/25/2027 - 2/5/2027, 10 days |
| Construction | Sprint 2: order workflow and billing | Developer, Project Lead, Product Owner | Sprint 1 increment | Working increment with the order lifecycle, delivery recording, invoices and payments; tests; sprint review notes | Build order creation, scheduling with driver and truck validation, dispatch, delivery completion, automatic invoice generation, payments and invoice status, and the dispatcher board. | 2/8/2027 - 2/19/2027, 10 days |
| Construction | Sprint 3: security, driver view, reports | Developer, UI/UX Designer, Project Lead, Product Owner | Sprint 2 increment | Working increment with authentication, role authorization, the driver mobile view, four reports and administration screens; tests; sprint review notes | Add sign-in with hashed passwords and role checks on every endpoint, build the driver's phone view, the refill, deliveries, driver and receivables reports with CSV export, and user, truck and price administration. | 2/22/2027 - 3/5/2027, 10 days |
| Testing | System, regression and user acceptance testing | QA Tester, Developer, Project Lead, Product Owner, three pilot users | Sprint 3 increment and the test plan | Test results, defect log, traceability matrix, signed user acceptance form, final test report | Run the full automated suites and the end-to-end tests in staging, fix and retest defects, then run scripted acceptance scenarios with one pilot user per role until the exit criteria are met. | 3/8/2027 - 3/16/2027, 7 days |
| Deployment | Provision, release, import and validate | Operations Engineer, Database Administrator, Developer, QA Tester, Office Manager | Signed user acceptance form | Production environment, deployed application, imported data, deployment runbook, smoke test results | Provision the server and managed database, configure TLS and firewalls, release the accepted build, apply migrations, import the spreadsheet data, create accounts and run the production smoke test. | 3/17/2027 - 3/19/2027, 3 days |
| Maintenance | Training, documentation and warranty support | Technical Writer, Project Lead, Operations Engineer | Deployed application | User guides, finalized technical documentation, recorded training sessions, support log | Finalize the role guides, deliver two training sessions, and support the staff through the thirty-day warranty period before moving to the monthly support agreement. | 3/22/2027 - 3/26/2027, 5 days, then ongoing |

```{=latex}
\end{landscape}
```

The milestones form a single critical path, because each phase depends on the
deliverable of the one before it. The two places with built-in slack are Construction,
where any story not finished in a sprint moves to the next sprint and the lowest
priority stories in Sprint 3 may be deferred to the support agreement, and Testing,
where the seven days include two days reserved for a second acceptance pass if the
first one finds defects.

# Environments and Costs

## Programming Environment

### Hardware Requirements

The development team needs three workstations. The developer and the user interface
designer each need a laptop with at least sixteen gigabytes of memory, a modern
multi-core processor and a solid-state drive, because they run the application
container, a PostgreSQL instance, the React development server and an IDE at the same
time. The quality assurance tester and the technical writer share a standard laptop
that runs a browser, the test tools and office software. The developer also needs an
Android phone or an iPhone for testing the driver's mobile view on a real device, since
browser emulation does not reproduce touch behavior or the viewport of a phone used in
a truck cab. A reliable internet connection is required for the source repository, the
cloud environments and the package registries. The production hardware is the cloud
virtual machine and managed database described in the deployment plan and costed below.

### Software Requirements

The back end is written in Python 3.15 using the FastAPI framework served by Uvicorn.
Python was chosen because it is the developer's primary language, which removes
ramp-up time on a short project, and because its ecosystem for web services and data
handling is mature. FastAPI was chosen because it is asynchronous and fast, because it
validates every request against Pydantic schemas before any business logic runs, and
because it generates the OpenAPI documentation automatically, which doubles as the API
reference deliverable without extra writing. Pydantic version 2 and pydantic-settings
provide the request and response contracts, field-level validation and typed
environment configuration with secret masking, so one definition serves validation,
documentation and configuration.

Data access uses SQLAlchemy 2 in asynchronous mode with the asyncpg driver, and schema
changes are managed by Alembic. SQLAlchemy was chosen because every query it issues is
parameterized, which closes off SQL injection by construction, because its declarative
models with mixins let shared columns such as primary keys, timestamps and the enabled
flag be defined once, and because its asynchronous session matches FastAPI. Alembic was
chosen because it versions every schema change so that development, staging and
production databases are brought to the same state by the same scripts. PostgreSQL 17
is the database because it is reliable, open source, has strong support for numeric
money columns, enumerated types, UUID keys and timezone-aware timestamps, and is
offered as a managed service by every major cloud provider.

The front end is a React 19 single-page application written in TypeScript and built
with Vite. React was chosen because its component model fits the role-specific screens
and the interactive search and report tables, and because the developer has prior
experience with it. TypeScript was chosen so that the client types can be generated
from the API's OpenAPI schema, which keeps the front end and the back end contract in
step at compile time. Vite was chosen for its fast development server and simple
production build, whose output is static files served by the same container as the
API, so there is still one deployable.

Dependency and environment management uses uv for Python and npm for the front end,
both chosen for reproducible installs from lock files so that every environment runs
the same versions. Logging uses Loguru for structured, low-ceremony log output. Testing
uses pytest with pytest-asyncio and httpx for the back end, Vitest and React Testing
Library for the front end, Playwright for end-to-end browser tests, and coverage.py for
coverage reports. These are the standard tools for their stacks and were chosen so that
a future developer will already know them. Docker provides an identical runtime in
development, staging and production, and the single image built from the repository is
what gets deployed. Git with a hosted GitHub repository provides version control, pull
request review, an issue tracker for defects and a continuous integration runner that
executes the test suites on every push. The IDE is PyCharm Professional, chosen because
it integrates the debugger, a database tool window and an HTTP client for manual
endpoint checks in one place and because the developer already works in it daily. The
browsers used for testing are current versions of Chrome, Firefox and Safari on the
desktop, and Chrome and Safari on phones.

## Environment Costs

The one-time costs are the workstations. Two developer-grade laptops at an estimated
one thousand five hundred dollars each and one standard laptop at an estimated one
thousand dollars come to four thousand dollars. These machines are already owned, but
their cost is included so that the true cost of the project is visible. A test phone is
estimated at three hundred dollars.

The recurring costs are small because every development tool in the stack is open
source. Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, uv, pytest,
Playwright, Node.js, React, TypeScript, Vite, Vitest, Docker and Git all cost nothing.
PyCharm Professional costs two hundred forty-nine dollars per year for the one developer
license. GitHub's free tier covers a private repository, pull requests, issues and
enough continuous integration minutes for a project of this size, so it costs nothing.
The cloud virtual machine for production costs twenty-four dollars per month, the
managed PostgreSQL instance costs fifteen dollars per month, and the smaller staging
environment costs twelve dollars per month, for a total of fifty-one dollars per month
or six hundred twelve dollars per year. The domain name costs twelve dollars per year,
and the TLS certificate from Let's Encrypt is free. The uptime monitor's free tier is
sufficient for one endpoint. The total first-year environment cost is therefore eight
hundred seventy-three dollars in recurring costs plus four thousand three hundred
dollars of hardware that is already owned, and the customer's ongoing cost after
handoff is approximately six hundred twenty-four dollars per year for hosting and the
domain.

| Item | Type | Cost |
|---|---|---|
| Two developer laptops | One-time, already owned | $3,000 |
| One standard laptop | One-time, already owned | $1,000 |
| Test phone | One-time | $300 |
| Open source development stack | Recurring | $0 |
| PyCharm Professional, one license | Recurring, per year | $249 |
| GitHub free tier | Recurring | $0 |
| Production virtual machine | Recurring, per year | $288 |
| Managed PostgreSQL | Recurring, per year | $180 |
| Staging environment | Recurring, per year | $144 |
| Domain name | Recurring, per year | $12 |
| TLS certificate and uptime monitor | Recurring | $0 |
| **First-year total** | | **$5,173** |

## Human Resource Requirements

The labor estimate below connects each task in the project timeline with the role that
performs it, the number of days and hours, and the hourly rate for that role. The rates
are those of a small regional consultancy. A working day is eight hours. Where a role
contributes only part of a phase, the number of days reflects that partial effort
rather than the length of the phase.

Planning is performed by the project lead for five days, which is forty hours at
seventy-five dollars per hour, for a cost of three thousand dollars.

Requirements analysis is performed by the project lead for five days, which is forty
hours at seventy-five dollars per hour, for three thousand dollars, and by the developer
for two days to review technical feasibility, which is sixteen hours at sixty-five
dollars per hour, for one thousand forty dollars.

Design is performed by the user interface designer for five days producing the
wireframes and mockups, which is forty hours at fifty-two dollars per hour, for two
thousand eighty dollars; by the developer for three days producing the class diagram,
entity-relationship diagram and architecture document, which is twenty-four hours at
sixty-five dollars per hour, for one thousand five hundred sixty dollars; and by the
quality assurance tester for two days writing the test plan, which is sixteen hours at
fifty dollars per hour, for eight hundred dollars.

Construction across the three sprints is performed by the developer for thirty days,
which is two hundred forty hours at sixty-five dollars per hour, for fifteen thousand
six hundred dollars; by the user interface designer for five days during Sprint 3
refining the driver's mobile view and the report layouts, which is forty hours at
fifty-two dollars per hour, for two thousand eighty dollars; and by the project lead for
two days per sprint running planning, reviews and retrospectives, which is six days or
forty-eight hours at seventy-five dollars per hour, for three thousand six hundred
dollars.

Testing is performed by the quality assurance tester for seven days executing the
system, regression and acceptance test scripts and maintaining the defect log, which is
fifty-six hours at fifty dollars per hour, for two thousand eight hundred dollars; by
the developer for four days fixing defects, which is thirty-two hours at sixty-five
dollars per hour, for two thousand eighty dollars; and by the project lead for two days
running user acceptance testing with the pilot users, which is sixteen hours at
seventy-five dollars per hour, for one thousand two hundred dollars.

Deployment is performed by the operations engineer, who also serves as the database
administrator, for three days, which is twenty-four hours at seventy dollars per hour,
for one thousand six hundred eighty dollars, and by the developer for one day building
the release image and supporting the release, which is eight hours at sixty-five
dollars per hour, for five hundred twenty dollars.

Maintenance during the handoff week is performed by the technical writer for five days
finalizing the user guides and technical documentation, which is forty hours at
forty-five dollars per hour, for one thousand eight hundred dollars, and by the project
lead for one day delivering the training sessions, which is eight hours at seventy-five
dollars per hour, for six hundred dollars. Warranty support in the following thirty
days is included in these figures as a fixed commitment, and the monthly support
agreement after that is priced separately.

| Phase | Role | Days | Hours | Rate | Cost |
|---|---|---|---|---|---|
| Planning | Project Lead | 5 | 40 | $75 | $3,000 |
| Requirements Analysis | Project Lead | 5 | 40 | $75 | $3,000 |
| Requirements Analysis | Developer | 2 | 16 | $65 | $1,040 |
| Design | UI/UX Designer | 5 | 40 | $52 | $2,080 |
| Design | Developer | 3 | 24 | $65 | $1,560 |
| Design | QA Tester | 2 | 16 | $50 | $800 |
| Construction (Sprints 1-3) | Developer | 30 | 240 | $65 | $15,600 |
| Construction (Sprint 3) | UI/UX Designer | 5 | 40 | $52 | $2,080 |
| Construction (Sprints 1-3) | Project Lead | 6 | 48 | $75 | $3,600 |
| Testing | QA Tester | 7 | 56 | $50 | $2,800 |
| Testing | Developer | 4 | 32 | $65 | $2,080 |
| Testing | Project Lead | 2 | 16 | $75 | $1,200 |
| Deployment | Operations Engineer / DBA | 3 | 24 | $70 | $1,680 |
| Deployment | Developer | 1 | 8 | $65 | $520 |
| Maintenance | Technical Writer | 5 | 40 | $45 | $1,800 |
| Maintenance | Project Lead | 1 | 8 | $75 | $600 |
| **Total** | | **86** | **688** | | **$43,440** |

The total labor cost is forty-three thousand four hundred forty dollars for six hundred
eighty-eight hours of work. Combined with the first-year environment cost, the total
cost of the project is forty-eight thousand six hundred thirteen dollars, of which four
thousand three hundred dollars is hardware the team already owns.

# Validation and Verification

Testing on this project is cyclical rather than a single phase at the end. Code is
written, tested, defects are identified, their causes are found, fixes are applied and
the code is tested again, and this loop runs inside every sprint as well as in the
dedicated Testing phase. Verification answers the question of whether the software was
built correctly against its specification, and validation answers the question of
whether the right software was built for the customer. Both are needed, because a
system can pass every test written from the specification and still fail to solve the
dispatcher's actual problem. The fictional roles involved are the developer, the quality
assurance tester, the project lead and the product owner, who is the customer's office
manager, together with three pilot users drawn from the staff.

## Testing Process

**Unit testing** is performed by the developer as the code is written, using pytest for
the back end and Vitest with React Testing Library for the front end. Every business
rule lives in a manager or a rules class that is isolated from HTTP and mostly from the
database, so it can be tested directly. The unit tests cover the order status
transitions, so that each allowed transition succeeds and each disallowed one is
rejected; the order-type rules, so that emergency orders carry the surcharge and the
highest priority, automatic orders fill the tank and will-call orders deliver the
requested amount; pricing, so that the unit price is the posted price plus the
surcharge plus the customer-type adjustment and subtotals round correctly to the cent;
assignment validation, so that a non-driver, a disabled driver, a driver whose license
has expired, a truck that cannot carry the load and a tank that belongs to another
customer are all rejected; and invoices and payments, so that due dates follow the
customer's terms, totals equal subtotal plus tax, status is derived correctly from the
payments applied, a payment cannot exceed the balance and an order cannot receive two
invoices. On the front end the component tests cover the order form rejecting invalid
gallons before submission, the dispatcher board showing only the actions allowed for an
order's current status, and the navigation hiding pages the signed-in role cannot use.
The unit test suite runs in seconds and must pass on the developer's machine before any
code is pushed.

**Integration testing** is performed by the developer and reviewed by the quality
assurance tester. These tests use httpx to drive the FastAPI application in process
against a dedicated PostgreSQL test database that is migrated and seeded fresh for each
run. Each endpoint is exercised for the success path, validation failures, not-found
cases and authorization failures, and end-to-end scenarios follow a record through the
layers: create a customer and tank, create an order, schedule it with a driver and
truck, dispatch it, deliver it, confirm the invoice and apply a payment. Role tests
confirm that a driver cannot create a customer, a dispatcher cannot create a user and an
unauthenticated request is refused. These tests prove that the layers work together and
that the security requirements hold at the boundary the customer actually uses.

**System and end-to-end testing** is performed by the quality assurance tester using
Playwright against the staging environment, which runs the same Docker image and
migrations as production. These automated browser tests play the roles of a dispatcher,
a driver and the office manager and perform the real daily workflows through the actual
user interface, including the driver's view on an emulated phone viewport. They
validate that the application behaves as a user experiences it rather than as the API
sees it. The tester also performs exploratory testing at the end of each sprint,
deliberately trying unusual sequences such as cancelling an order that a driver is
about to complete.

**Regression testing** is automatic. The full unit and integration suites run in the
continuous integration pipeline on every push to the repository and on every pull
request, and the end-to-end suite runs nightly against staging and before every
release. A pull request cannot be merged while any test fails, which prevents a fix in
one place from silently breaking another.

Verification is handled by the unit, integration and regression suites, which check the
software against the software requirements specification, and by the traceability
matrix, which the quality assurance tester maintains to show that every user story has
at least one automated test. Validation is handled by the sprint reviews, in which the
product owner uses the increment with sample data every two weeks and corrects
misunderstandings early, and by user acceptance testing, which is the final validation
before deployment.

**User acceptance testing** occurs in the Testing phase, after the system and
regression suites have passed in staging and all critical and major defects have been
fixed. It runs over five business days in the staging environment, which holds a copy
of the company's real customer data imported for the purpose and then destroyed
afterward. The project lead works directly with the users. The product owner and three
pilot users, one dispatcher, one driver and the owner in the administrator role, each
receive scripted scenarios written in business language and derived from the
acceptance criteria of their user stories. An example scenario reads, "A customer calls
and has run out of oil. Schedule an emergency delivery for today, dispatch it, record
the delivery from the driver's phone and confirm that the surcharge appears on the
invoice." For each scenario the project lead records the expected result, the actual
result and a pass or fail, together with any comment the user makes about confusion or
missing information, even when the scenario technically passes. Requirements are
confirmed when every scenario for a role passes and the user says, in their own words,
that the application lets them do their job. The product owner signs an acceptance form
listing the scenarios and their outcomes, and that form is the dependency for
deployment.

## Analyzing Test Results

When an automated test fails in the continuous integration pipeline, the pipeline
blocks the change from merging and notifies the developer. The developer's first step
is to reproduce the failure locally and to reduce it to the smallest failing test. The
root cause analysis then follows the layers of the architecture. The developer checks
whether the request was rejected by schema validation, whether a manager applied a
business rule differently than the specification states, whether the data access layer
returned the wrong rows, or whether a route wired the pieces together incorrectly, and
uses the application logs, the debugger and the Git history of the files involved to
find the specific change or assumption that introduced the problem. The failing test is
kept and, if the root cause is a rule that had no test, a new test is written that
fails for the right reason. Only then is the fix made, and the fix is complete when the
new and existing tests pass locally and in the pipeline.

When a defect is found by the quality assurance tester or by a user during acceptance
testing, it is logged as an issue in the GitHub repository's issue tracker with the
steps to reproduce, the expected and actual behavior, screenshots or log excerpts, the
environment and a severity. The severity scale has four levels. Critical means data
loss, a security bypass or a core workflow that cannot complete. Major means a feature
works incorrectly with no workaround. Minor means incorrect behavior with a workaround
or a cosmetic problem in a report. Trivial means wording or formatting. The project
lead reviews new issues every morning, confirms the severity, decides which issues are
fixed in the current sprint and which are deferred, and assigns each issue to the
developer. The developer knows how to approach the fix because the issue carries the
reproduction steps and because the root cause analysis described above is applied to
every defect regardless of how it was found. For a defect reported by a user, the
analysis also asks whether the cause is a technical fault, a flaw in the interface
design or a misunderstanding of the requirement, because each of those leads to a
different change. A technical fault is fixed in code. An interface flaw goes back to
the user interface designer for a revised mockup before it is rebuilt. A requirement
misunderstanding is taken to the product owner, the acceptance criteria are rewritten,
and only then is the code changed.

Every fix is made on a feature branch in source control, is accompanied by a regression
test, and is submitted as a pull request. The project lead reviews the pull request for
correctness and for whether the fix addresses the cause rather than the symptom, and
the continuous integration pipeline runs the full suites. After the merge the quality
assurance tester deploys the build to staging, re-runs the failing scenario and the
related regression tests, and closes the issue only when the fix is verified there. A
fix is never released directly to production. User acceptance scenarios that failed are
re-run in full, not just the failing step, and a user who reported a problem is shown
the fix and asked to confirm it before the scenario is marked as passed.

Test results are also analyzed in aggregate. At the end of each sprint the project lead
and the quality assurance tester review the defect log by severity and by the layer in
which the root cause was found, and they review the coverage report for business rules
that no test exercises. A cluster of defects in one layer points to a design weakness
rather than a series of isolated mistakes, and it becomes a retrospective topic. For
example, if several defects trace back to validation that was missing from a schema,
the team adds a rule that every new field must have a validation test before the story
is accepted. If acceptance testing shows that users repeatedly misunderstand a screen,
the team changes how it writes acceptance criteria so that they describe what the user
sees and not only what the system stores. The trend in open defects, the time from
report to verified fix, and the proportion of acceptance scenarios that pass on the
first attempt are tracked from sprint to sprint and reported in the weekly status
meeting with the owner, and they shape how the team codes, tests and writes
requirements in the sprints that follow.

## Completion Criteria

Testing is complete when all of the following exit criteria are met. One hundred
percent of the unit and integration tests pass in the continuous integration pipeline
on the release candidate. Line coverage is at least ninety percent of the managers,
schemas and data access packages and at least eighty percent overall, with every gap
reviewed and either covered or explicitly accepted. The end-to-end suite passes against
staging. There are no open critical or major defects, and every open minor or trivial
defect is listed in the release notes with the product owner's agreement to defer it.
Every user story in the traceability matrix has at least one passing automated test
and, where it is user-facing, one passed acceptance scenario. Every acceptance scenario
has passed for every role. Final approval is a joint decision. The quality assurance
tester confirms in writing that the exit criteria are met and that the build is stable,
the project lead reviews the final test report, and the product owner signs the
acceptance form. Only a build that has received all three is deployed to production.

## Justification

These methods were chosen because each one catches a class of defect that the others
cannot, and together they trace a clear path from the customer's needs to evidence that
those needs are met. Unit tests are justified because the business rules are where the
customer's money and schedule are decided, so a defect there is both likely and
expensive, and because these tests run in seconds on every change, which makes them the
cheapest place to find a problem. Integration tests are justified because they prove
the layers work together and that the role-based security holds at the boundary a real
client uses, which no unit test can show. End-to-end tests and exploratory testing are
justified because they exercise the application as a dispatcher or driver experiences
it, including the phone view, and catch interface and workflow problems that are
invisible at the API. Continuous regression testing is justified because a small team
cannot afford to re-test everything by hand after each fix, and because it guarantees
that a fix in one place does not break another. Root cause analysis is justified
because fixing a symptom leaves the underlying fault to reappear elsewhere, and because
classifying causes is what turns individual defects into process improvements. User
acceptance testing is justified because it is the only step that validates the product
against the problem described at the start of this proposal rather than against the
specification derived from it, and the sprint reviews are justified because they give
the same validation earlier and more cheaply every two weeks. Together these practices
ensure that the application Northfield Fuel receives is correct against its rules,
secure at its boundaries, usable by its staff and demonstrably the product they asked
for.
