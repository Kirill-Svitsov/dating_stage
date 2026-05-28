.PHONY: help test test-all test-clean test-quick test-file test-func test-module test-verbose test-cov

GREEN := \033[0;32m
YELLOW := \033[0;33m
RED := \033[0;31m
BLUE := \033[0;34m
NC := \033[0m

DOCKER_EXEC := docker exec -it dating_api
DB_USER := postgres
TEST_DB := dating_db_test
PYTEST_OPTS := -v --asyncio-mode=auto --tb=short
PYTEST_VERBOSE := $(PYTEST_OPTS) -s --log-cli-level=INFO
PYTEST_COV := $(PYTEST_OPTS) --cov=api --cov=db --cov=core --cov-report=term-missing

help:
	@echo "$(BLUE)Тесты Dating App$(NC)"
	@echo ""
	@echo "$(GREEN)Основные команды:$(NC)"
	@echo "  make test-all     - Полный цикл: БД → тесты → очистка"
	@echo "  make test-quick   - Быстрый запуск (БД не пересоздаётся)"
	@echo "  make test-clean   - Удалить тестовую БД и кэш"
	@echo ""
	@echo "$(GREEN)Точечный запуск:$(NC)"
	@echo "  make test-file FILE=tests/test_auth.py"
	@echo "  make test-func FUNC=tests/test_auth.py::TestAuth::test_login_success"
	@echo "  make test-module MODULE=auth"
	@echo ""
	@echo "$(GREEN)Дополнительные опции:$(NC)"
	@echo "  make test-verbose - С выводом логов"
	@echo "  make test-cov     - С отчётом о покрытии"
	@echo ""

check-test-db:
	@echo "$(GREEN)Проверка тестовой БД...$(NC)"
	@DB_EXISTS=$$(docker exec dating_postgres psql -U $(DB_USER) -tAc "SELECT 1 FROM pg_database WHERE datname='$(TEST_DB)' 2>/dev/null" || echo "0") ; \
	if [ "$$DB_EXISTS" = "1" ]; then \
		echo "$(YELLOW)Тестовая БД уже существует$(NC)"; \
	else \
		echo "$(GREEN)Создание тестовой БД...$(NC)"; \
		docker exec -i dating_postgres psql -U $(DB_USER) -c "CREATE DATABASE $(TEST_DB);" 2>/dev/null || true; \
	fi

copy-tests:
	@echo "$(GREEN)Копирование тестов...$(NC)"
	@docker cp tests/. dating_api:/app/tests/ 2>/dev/null || true

run-tests:
	@echo "$(GREEN)Запуск тестов...$(NC)"
	@$(DOCKER_EXEC) pytest tests/ $(PYTEST_OPTS)

drop-test-db:
	@echo "$(GREEN)Удаление тестовой БД...$(NC)"
	@docker exec -i dating_postgres psql -U $(DB_USER) -c "DROP DATABASE IF EXISTS $(TEST_DB);" 2>/dev/null || true

clean-test-cache:
	@echo "$(GREEN)Очистка кэша...$(NC)"
	@$(DOCKER_EXEC) bash -c "rm -rf /app/tests/__pycache__ /app/.pytest_cache /app/__pycache__ 2>/dev/null || true"

test-all: drop-test-db check-test-db copy-tests run-tests clean-test-cache
	@echo "$(GREEN)Все тесты пройдены!$(NC)"

test-quick: copy-tests run-tests clean-test-cache
	@echo "$(GREEN)Быстрый запуск завершён!$(NC)"

test-clean: drop-test-db clean-test-cache
	@echo "$(GREEN)Тестовая среда очищена$(NC)"

test-file: copy-tests
	@if [ -z "$(FILE)" ]; then \
		echo "$(RED)Ошибка: укажите файл через FILE=...$(NC)"; \
		exit 1; \
	fi
	@echo "$(GREEN)Запуск файла: $(FILE)$(NC)"
	@$(DOCKER_EXEC) pytest $(FILE) $(PYTEST_OPTS)

test-func: copy-tests
	@if [ -z "$(FUNC)" ]; then \
		echo "$(RED)Ошибка: укажите функцию через FUNC=...$(NC)"; \
		exit 1; \
	fi
	@echo "$(GREEN)Запуск теста: $(FUNC)$(NC)"
	@$(DOCKER_EXEC) pytest $(FUNC) $(PYTEST_OPTS) -s

test-module: copy-tests
	@if [ -z "$(MODULE)" ]; then \
		echo "$(RED)Ошибка: укажите модуль через MODULE=...$(NC)"; \
		exit 1; \
	fi
	@echo "$(GREEN)Запуск модуля: $(MODULE)$(NC)"
	@$(DOCKER_EXEC) pytest tests/test_$(MODULE).py $(PYTEST_OPTS)

test-verbose: copy-tests
	@echo "$(GREEN)Запуск с подробным выводом...$(NC)"
	@$(DOCKER_EXEC) pytest tests/ $(PYTEST_VERBOSE)

test-cov: copy-tests
	@echo "$(GREEN)Запуск с покрытием кода...$(NC)"
	@$(DOCKER_EXEC) pytest tests/ $(PYTEST_COV)
