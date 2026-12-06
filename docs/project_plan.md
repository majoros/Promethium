# Promethium: Heating Oil Delivery Management System

## Project Proposal and Development Plan

Prepared by: Chris Majoros
Date: 2026-12-06
Version: 1.0

---

## A. Business Problem and Opportunity

### The customer

The customer is a small, family-run heating oil delivery company. It serves a few
thousand residential and commercial accounts across a cluster of nearby towns with a
fleet of three to five trucks and a staff of one or two office dispatchers plus a
handful of drivers. All data used during development is fictitious sample data; no
real company records are involved.

### The challenge the customer encounters

The company runs its business on a mix of paper tickets, a shared spreadsheet, and the
memory of the office staff. This creates recurring, costly problems:

1. **Scattered customer information.** Contact details, delivery addresses, tank
   sizes and special delivery instructions live in different places. A customer with
   two tanks at two addresses is often recorded as two different customers, or as one
   customer with the second address scribbled in a notes column.
2. **Error-prone order handling.** Orders are phoned in and written on tickets. The
   dispatcher has no reliable way to see which orders are pending, which are
   scheduled, which are on a truck right now, and which have been delivered. Orders are
   occasionally lost, double-booked, or assigned to a truck that cannot carry the
   requested volume.
3. **Run-outs and emergency calls.** Without a usage projection, the office cannot see
   which customers are likely to run dry. Run-outs generate emergency deliveries that
   disrupt the day's route and damage the customer relationship.
4. **Slow, inconsistent billing.** Invoices are typed up days after a delivery, often
   from a driver's handwritten gallon count. Payment terms differ between residential
   and commercial accounts but are applied by memory. Unpaid balances are tracked by
   hand and frequently missed.
5. **No management visibility.** The owner cannot easily answer basic questions such as
   gallons delivered last month, gallons per driver, outstanding receivables, or how
   many emergency deliveries occurred this season.

### The opportunity

A single, purpose-built system that holds customers, tanks, trucks, drivers, orders,
invoices and payments in one place removes the hand-offs where information is lost
today. Because the domain is small and well understood, a focused web application can
replace the spreadsheet and paper tickets without the cost and complexity of a large
commercial fuel-distribution suite.

### How the proposed software product fulfills customer needs

Promethium is a web-based Heating Oil Delivery Management System built as a REST API
with a React single-page front end. It addresses each challenge directly:

| Customer need | Promethium capability |
|---|---|
| One record per customer, with every delivery location | Customer accounts own one or more tanks. Each tank carries its own delivery address, capacity, delivery instructions and last-delivery date. Customers are searchable by name, address and town. |
| Reliable order tracking | Every order moves through an enforced status lifecycle: Pending, Scheduled, Dispatched, Delivered, Cancelled. Illegal transitions (for example, re-opening a delivered order) are rejected by the business layer. Orders are searchable by date, status and driver. |
| Correct assignment of drivers and trucks | When an order is scheduled, the system verifies that the assigned user is an active driver with a valid license on the delivery date and that the assigned truck can carry the requested gallons. |
| Fewer run-outs | Each tank stores capacity and estimated daily usage, which feeds a "customers due for refill" report so the office can schedule automatic deliveries before a run-out happens. |
| Order types with different rules | Automatic, Will-Call and Emergency orders share a common rule set but differ in priority, whether the driver fills the tank, and whether a per-gallon surcharge applies. Emergency orders jump the queue and carry a surcharge automatically. |
| Accurate, prompt billing | Delivering an order records the gallons actually pumped and generates an invoice from the delivered quantity, the posted price, the order-type surcharge and the customer-type price adjustment. Due dates follow the customer's own payment terms. |
| Unpaid balance tracking | Payments (cash, check, credit card, ACH) are applied against invoices. Invoice status (Open, Partial, Paid, Void) is derived from the payments recorded, and overdue invoices are reported automatically. |
| Management reporting | Reports cover deliveries by period, gallons per driver, outstanding balances and customers due for refill. |
| Appropriate access for each staff member | Three roles -- Admin, Dispatcher and Driver -- see and do only what their job requires. Drivers record deliveries; dispatchers manage customers and orders; admins manage users, trucks and pricing. |

The expected business outcomes are fewer lost or mis-assigned orders, fewer emergency
run-outs, invoices issued the same day as delivery, visible receivables, and reports the
owner can pull in seconds instead of hours.

---

## B. Software Development Life Cycle Methodology

### Methodology: Agile (Scrum-based, iterative and incremental)

Promethium will be built with an Agile methodology based on Scrum, using short,
fixed-length sprints of one week. Agile fits this project for three reasons:

- **The customer is small and available.** Short sprints with a working increment at
  the end of each one let the customer react to real screens and real data rather than
  to a specification document, which is how requirements are most reliably refined for
  a business that has never had a system of record before.
- **The team is small.** One developer carries most of the work. Heavy up-front
  documentation and formal phase gates would add overhead without adding control.
  A visible backlog, a sprint goal and a short review each week give the right amount
  of structure.
- **Scope is well bounded but details are not.** The entities and workflows are clear;
  the exact pricing rules, report layouts and validation messages are not. Iteration
  lets those details settle while the stable core is built first.

A light up-front phase (inception and architecture) precedes the sprints so that the
data model and the layered design are agreed before code accumulates on top of them.
A hardening, deployment and closeout phase follows the final sprint.

### B.1 Deliverables for each phase

| Phase | Purpose | Deliverables |
|---|---|---|
| 1. Inception and requirements | Agree on the problem, the users and the scope. | Problem statement; user roles and personas; prioritized product backlog of user stories with acceptance criteria; definition of done; this project plan. |
| 2. Architecture and design | Settle the structure that every sprint builds on. | UML class diagram of the domain model; entity-relationship diagram; layered architecture description (routes, managers, CRUD, models, schemas); API conventions (response envelope, search and paging options, error format); configuration and environment strategy; initial Docker setup. |
| 3. Development sprints (Sprints 1-5) | Deliver working, tested increments. | Per sprint: sprint goal and sprint backlog; working code merged to the main branch; unit and integration tests for the increment; updated API documentation (generated OpenAPI); sprint review notes with customer feedback; retrospective action items. Across the sprints the increments are: foundation (config, database engine, models, schemas, CRUD, managers); core entity endpoints; order, invoice and payment workflows; authentication and role-based access; reports and search. |
| 4. Testing and hardening | Verify the whole system against the backlog and acceptance criteria. | Requirements traceability matrix; unit test results with coverage report; integration test results; user acceptance test scripts and signed-off results; defect log with resolutions. |
| 5. Deployment | Make the product available to the customer. | Production Docker image containing the API and the built React client; database migration scripts (Alembic); deployed cloud environment with managed PostgreSQL; environment configuration and secrets checklist; deployment runbook. |
| 6. Closeout and handoff | Hand the product to the customer and the course reviewer. | User guide for each role; technical documentation (architecture, data model, setup, operations); final test summary; source repository tagged with the release version; lessons-learned summary. |

### B.2 Development plan and anticipated outcomes

**Approach.** Development proceeds bottom-up through the layers, then feature by
feature. The foundation sprint produces the configuration system, the asynchronous
database engine, the SQLAlchemy models, the Pydantic schemas, a generic CRUD base and a
generic manager base. Every later feature is then a thin, consistent addition: a model,
a schema set (create, update, read, search options), a CRUD class, a manager that holds
the business rules, a route module that exposes the manager over HTTP, and the React
screens that consume it.

**Design principles applied.**

- *Layered architecture.* Routes handle HTTP only. Managers hold validation and
  business rules. CRUD classes hold database access. Models define storage. Schemas
  define the contract with the client. No layer reaches past its neighbor.
- *Object-oriented design.* Shared behavior lives in mixins and base classes (primary
  key, timestamps, enabled flag, generic CRUD, generic manager). Order-type behavior is
  modeled as a small class hierarchy (base order rules with Automatic, Will-Call and
  Emergency subclasses) so pricing and routing rules are polymorphic rather than a chain
  of conditionals. Customer-type pricing and payment terms follow the same pattern.
  Internal state such as order status is encapsulated behind manager methods that
  enforce the allowed transitions.
- *Security by construction.* All database access goes through the ORM with
  parameterized queries. Input is validated by Pydantic schemas before it reaches
  business logic. Passwords are stored only as salted hashes. Access to each endpoint is
  gated by role.
- *Small, reviewable increments.* Each change is committed separately with a clear
  message so progress is traceable and any step can be reverted.

**Anticipated outcomes.**

1. A deployed, cloud-hosted web application that supports the full daily workflow of
   the customer: look up a customer, create an order, schedule and dispatch it, record
   the delivery, invoice it, and apply payment.
2. Role-based access with Admin, Dispatcher and Driver roles and hashed credentials.
3. A reporting module covering deliveries by period, gallons per driver, outstanding
   balances and customers due for refill.
4. An automated test suite covering the business rules (order transitions,
   driver and truck validation, pricing, invoice balance and status) and the API
   endpoints, with results and coverage reported.
5. Complete documentation: UML and data model diagrams, technical documentation, a user
   guide, and a test summary.
6. A customer that can retire its spreadsheet and paper tickets.

### B.3 Projected timeline

The project starts 2026-12-06 and ends 2027-02-09, a span of just over nine weeks. Dates are
inclusive. Sprint 3 is extended to two weeks to absorb the end-of-year holidays, and Sprint 5 runs
ten days to cover the React client.

| ID | Milestone | Start | End | Duration | Depends on | Resources |
|---|---|---|---|---|---|---|
| M1 | Inception: problem statement, roles, product backlog, project plan | 2026-12-06 | 2026-12-08 | 3 days | -- | Developer, Customer representative |
| M2 | Architecture and design: UML class diagram, ERD, layered design, API conventions | 2026-12-07 | 2026-12-10 | 4 days | M1 | Developer, Customer representative (review) |
| M3 | Sprint 1, foundation: config, DB engine, mixins, models, schemas, CRUD, managers, Docker dev setup | 2026-12-06 | 2026-12-14 | 9 days | M2 (design frozen by 12-10) | Developer |
| M4 | Sprint 2, core entities: REST endpoints and search for customers, tanks, trucks, users; Alembic migrations | 2026-12-15 | 2026-12-21 | 7 days | M3 | Developer |
| M5 | Sprint 3, workflows: order lifecycle, driver and truck validation, delivery recording, invoice generation, payments | 2026-12-22 | 2027-01-04 | 14 days | M4 | Developer, Customer representative (sprint review) |
| M6 | Sprint 4, security: authentication, password hashing, role-based authorization on every endpoint | 2027-01-05 | 2027-01-11 | 7 days | M5 | Developer |
| M7 | Sprint 5, reporting and front end: four reports, refill projection, React UI for each role | 2027-01-12 | 2027-01-21 | 10 days | M5 | Developer, Customer representative (sprint review) |
| M8 | Testing and hardening: traceability matrix, full unit and integration run, UAT, defect fixes | 2027-01-22 | 2027-01-28 | 7 days | M6, M7 | Developer, Customer representative (UAT), Test users (one per role) |
| M9 | Deployment: production image, managed PostgreSQL, cloud environment, runbook | 2027-01-29 | 2027-02-02 | 5 days | M8 | Developer |
| M10 | Closeout: user guide, technical documentation, test summary, release tag, handoff | 2027-02-03 | 2027-02-09 | 7 days | M9 | Developer, Customer representative (sign-off), Course reviewer |

Milestone dependencies form a single critical path: M1, M2, M3, M4, M5, then M6 and
M7 in sequence, then M8, M9, M10. M6 and M7 both depend only on M5 and could run in
parallel if a second developer were available; with one developer they are sequenced.
A one-week buffer is held inside M5 and M8 for slippage.

---

## C. Programming Environments, Costs and Human Resources

### Programming environments and justification

| Component | Choice | Justification |
|---|---|---|
| Languages | Python 3.15 (API), TypeScript (front end) | Python has a mature ecosystem for web services and data handling and is the developer's primary language, which removes ramp-up time. TypeScript gives the front end compile-time checking against the API contract. |
| Web framework | FastAPI with Uvicorn | Asynchronous, high performance, automatic OpenAPI documentation and request validation from Pydantic schemas. The generated docs double as the API reference deliverable. |
| Data validation and settings | Pydantic v2 and pydantic-settings | Single source of truth for request and response contracts, field-level validation, and typed environment configuration with secret masking. |
| ORM and database driver | SQLAlchemy 2.x (async) with asyncpg | Parameterized queries by default, declarative models with mixins for shared columns, async sessions matching FastAPI, and a connection pool tuned per environment. |
| Database | PostgreSQL 16 | Reliable, open source, strong support for numeric money columns, enums, UUID keys and timezone-aware timestamps. Available as a managed service from every major cloud provider. |
| Migrations | Alembic | Versioned schema changes that can be applied identically in development, test and production. |
| Dependency and environment management | uv | Fast, reproducible installs with a lock file so every environment runs the same versions. |
| Logging | Loguru | Structured, low-ceremony logging for debugging during development and diagnostics in production. |
| Testing | pytest, pytest-asyncio, httpx, coverage.py (API); Vitest and React Testing Library (front end) | Standard Python test stack; httpx drives the FastAPI app in-process for integration tests; coverage reports are a required deliverable. Vitest runs component tests for the React client in the same CI step. |
| Containerization | Docker | Identical runtime in development and production; a single image is what gets deployed. |
| Source control | Git with a hosted remote (GitHub) | Version history, branching, and a place for the reviewer to inspect the code and documentation. |
| IDE | PyCharm | Integrated debugger, database tool window and HTTP client used for manual endpoint checks. |
| Cloud hosting | A small Linux container host plus managed PostgreSQL (for example a $12-25 per month VM or container service and the smallest managed database tier) | Meets the cloud-deployment requirement at minimal cost; the Docker image runs unchanged. |
| Front end | React 19 with TypeScript, built with Vite, calling the FastAPI REST API | A component model fits the role-specific screens (dispatcher board, driver delivery form, admin pages) and the interactive search and report tables. TypeScript types are generated from the OpenAPI schema so the client and API contract stay in step. The production bundle is static files served by the same container, so there is still one deployable. |

### Related costs

All development software is open source or free for this use. The only cash costs are
hosting during the test and deployment window.

| Item | Unit cost | Quantity | Total |
|---|---|---|---|
| Python, FastAPI, SQLAlchemy, PostgreSQL, Alembic, uv, pytest, Docker, Git | $0 (open source) | -- | $0 |
| Node.js, React, TypeScript, Vite, Vitest | $0 (open source) | -- | $0 |
| PyCharm | $0 (Community edition or existing license) | -- | $0 |
| GitHub repository | $0 (free tier) | -- | $0 |
| Cloud container host | $20 per month | 2 months | $40 |
| Managed PostgreSQL (smallest tier) | $15 per month | 2 months | $30 |
| Domain name (optional) | $12 per year | 1 | $12 |
| Developer labor (in kind) | $50 per hour (notional) | 192 hours | $9,600 |
| **Total cash outlay** | | | **$82** |
| **Total including notional labor** | | | **$9,682** |

Labor is shown at a notional rate to make the true cost of the project visible; it is
not billed to the customer. Hosting costs continue at roughly $35 per month after
handoff and are the customer's ongoing operating cost.

### Human resources required for each task

| Role | Who | Responsibilities | Tasks (milestones) |
|---|---|---|---|
| Developer and project lead | Chris Majoros | Requirements gathering, architecture, all coding, automated testing, deployment, documentation, sprint planning and reviews. | M1 through M10 |
| Customer representative | Office manager of the heating oil company (fictional stakeholder; the course instructor acts in this role) | Supplies business rules, prioritizes the backlog, attends sprint reviews, performs user acceptance testing, signs off on the release. | M1, M2, M5, M7, M8, M10 |
| Test users | One person per role: Admin, Dispatcher, Driver (drawn from classmates or colleagues) | Execute UAT scripts for their role and report defects. | M8 |
| Course reviewer | Course evaluator | Reviews the final deliverables against the rubric. | M10 |

Estimated developer effort by milestone, totaling about 192 hours over nine weeks:
M1 6 h, M2 10 h, M3 24 h, M4 20 h, M5 36 h, M6 18 h, M7 36 h, M8 20 h, M9 10 h,
M10 12 h.

---

## D. Testing

### D.1 Methods for validating and verifying that the product meets customer needs

Verification answers "did we build the product right"; validation answers "did we build
the right product". Promethium uses both, at four levels.

**1. Unit tests (verification).** Every business rule lives in a manager or a rules
class, isolated from HTTP and mostly from the database, which makes it directly
testable. Unit tests will cover:

- Order status transitions: each allowed transition succeeds and each disallowed one
  (for example Delivered to Scheduled, or Cancelled to anything) raises an invalid-state
  error.
- Order-type rules: Emergency orders carry the surcharge and the highest priority;
  Automatic orders fill the tank; Will-Call orders deliver the requested amount.
- Pricing: unit price equals posted price plus surcharge plus customer-type
  adjustment, never below zero; subtotals round half-up to the cent; delivered gallons
  override requested gallons once recorded.
- Assignment validation: a non-driver, a disabled driver, or a driver whose license
  expires before the delivery date is rejected; a truck that cannot carry the requested
  gallons is rejected; a tank that belongs to a different customer or is disabled is
  rejected.
- Invoices and payments: due date equals issue date plus the customer's payment terms;
  total equals subtotal plus tax; balance due and status (Open, Partial, Paid, Void)
  are derived correctly from the payments applied; an order cannot receive two
  invoices.
- Schema validation: required fields, numeric ranges, and enum values are enforced
  before data reaches the business layer.

The unit-test suite is justified because the business rules are where the customer's
money and schedule are decided; a defect there is both likely and expensive, and these
tests run in seconds on every change.

**2. Integration and API tests (verification).** Using httpx against the FastAPI
application with a dedicated PostgreSQL test database, each endpoint is exercised for
the success path, validation failures, not-found cases, and authorization failures.
End-to-end scenarios follow a record through the system: create customer and tank,
create order, schedule with driver and truck, dispatch, deliver, confirm the invoice,
apply payment, confirm the balance. Role tests confirm that a Driver cannot create a
customer, a Dispatcher cannot create a user, and an unauthenticated request is refused.
These tests are justified because they prove the layers work together and that the
security requirements hold at the boundary the customer actually uses.

On the front end, Vitest and React Testing Library cover the components that carry
business meaning: the order form rejects invalid gallons before submission, the
dispatcher board shows only the actions allowed for the order's current status, and
the navigation hides pages the signed-in role cannot use. The API is mocked in these
tests so they stay fast; the real API is exercised by the integration suite above.

**3. Requirements traceability (validation).** Each user story in the backlog is
mapped to the tests that demonstrate it in a traceability matrix. A story is not
considered done until at least one automated test and, where the story is user-facing,
one UAT step covers it. This guarantees that every stated customer need is checked and
that no test exists without a reason.

**4. User acceptance testing (validation).** During the hardening milestone the
customer representative and one test user per role run scripted scenarios written in
business language ("A customer calls and has run out of oil; schedule an emergency
delivery for today and confirm the surcharge appears on the invoice"). Each script
records expected and actual results and a pass or fail. UAT is the final check that the
system solves the problem described in Section A, not just that it matches the
specification. Sprint reviews provide the same kind of feedback earlier and more
cheaply, which is why they are held every week.

Supporting practices: tests run automatically on every push to the repository; a
change that breaks a test is not merged; manual exploratory testing of the React UI
is performed at the end of each sprint using the fictitious sample data set.

### D.2 How test results will be analyzed

**Pass/fail and trend.** Every automated run produces a report listing total tests,
passed, failed and skipped. The target at release is 100 percent of unit and
integration tests passing. Results from each sprint are recorded so the trend of
failures and fixes is visible over the project.

**Coverage.** Coverage reports are generated with coverage.py. The target is at least
90 percent line coverage of the managers, schemas and CRUD packages, and at least 80
percent overall. Coverage is read as a gap finder, not as a goal in itself: any
business rule with no covering test is added to the backlog for the next sprint.

**Defect classification.** Each failure, whether from an automated test or UAT, is
logged with a severity:

| Severity | Definition | Release rule |
|---|---|---|
| Critical | Data loss, security bypass, or a core workflow (order to invoice to payment) cannot complete | Must be fixed before release |
| Major | A feature works incorrectly with no workaround | Must be fixed before release |
| Minor | Incorrect behavior with a workaround, or a cosmetic problem in a report | Fixed if time allows, otherwise documented |
| Trivial | Wording, formatting | Documented |

Defects are also tagged by layer (schema, manager, CRUD, route, UI) so that a cluster
in one layer points to a design weakness rather than an isolated mistake.

**Traceability review.** The traceability matrix is reviewed at the end of hardening.
Any requirement without a passing test or UAT step is either covered before release or
explicitly deferred with the customer's agreement.

**UAT analysis.** UAT results are summarized per role and per scenario. The release
criterion is that every scenario passes for every role, with the customer
representative's signature on the summary. Scenarios that fail are traced back to a
defect, fixed, and re-run in full, not just the failing step.

**Final test summary.** The closeout deliverable consolidates the last automated run,
the coverage report, the defect log with resolutions, the traceability matrix and the
signed UAT summary into a single test report that accompanies the user guide and
technical documentation.
