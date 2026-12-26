# Federal applications

Federal application ownership boundary. Federal services are maintained and released independently of provincial services.

Planned service packages:
- `identity-provider/`: synthetic identity provider and provider-side X-Road service description.
- `interoperability-consumer/`: federal consumer routes and X-Road client configuration.
- `business-registry/`: national business-registry demonstrator, with its own database and migrations.

Each package will receive its own Docker build context, dependency manifest, tests, environment-variable contract, migration chain, CI workflow, and deployment documentation during the source migration. The current compatibility implementation remains under `backend/app` until that migration is complete.
