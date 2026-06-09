.PHONY: up down seed train evaluate test load-test failure-test report clean logs

up:
	docker compose up --build -d
	@echo "Waiting for services to be healthy..."
	@sleep 5
	docker compose ps

down:
	docker compose down -v

seed:
	bash scripts/seed.sh

train:
	bash scripts/train.sh

evaluate:
	bash scripts/evaluate.sh

test:
	cd java-api && ./gradlew test
	cd python-ranker && python -m pytest tests/ -v

load-test:
	bash scripts/load_test.sh

failure-test:
	bash scripts/failure_test.sh

report:
	$(MAKE) evaluate
	$(MAKE) load-test

clean:
	docker compose down -v
	rm -rf python-ranker/models/*.pt
	rm -rf reports/eval_metrics.json reports/eval_report.md reports/performance_report.md reports/failure_recovery_report.md
	rm -rf benchmarks/results/*

logs:
	docker compose logs -f

logs-java:
	docker compose logs -f java-api

logs-python:
	docker compose logs -f python-ranker

logs-kafka:
	docker compose logs -f kafka

health:
	curl -s http://localhost:8080/health | python3 -m json.tool
