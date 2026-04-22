# Chroma module runs inside the root Docker Compose stack.

## Start all services

```shell
cd /mnt/d/Desktop/Desktop/MLOps/prod-interview-practice
docker compose up --build
```

## Endpoints

- Chroma API docs: `http://localhost:8009/docs`
- Main API docs: `http://localhost:8008/docs`
- Gateway: `http://localhost:8080`

## Notes

- Do not run local Python commands for this module.
- Postgres metadata table setup is executed in container startup.