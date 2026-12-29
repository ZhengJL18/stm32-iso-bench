# Run from project root. Targets never flash a board or send radio commands.
CC ?= gcc
PYTHON ?= python3
DIR := build/fw
SRC := firmware/src/rm_frame.c firmware/src/rm_safe.c firmware/src/rm_bridge.c
HDR := firmware/include/rm_limits.h firmware/include/rm_frame.h firmware/include/rm_safe.h firmware/include/rm_bridge.h
FLAGS := -std=c11 -Wall -Wextra -Werror -Wconversion -Wsign-conversion -Wpedantic -Wshadow -Wstrict-prototypes -I firmware/include
HDR += firmware/tests/rig.h
TEST := firmware/tests/test_safe.c
SELF := firmware/tests/selftest.c

.PHONY: module-check
module-check: | $(DIR)
	$(PYTHON) firmware/tests/test_diag.py
	$(PYTHON) firmware/tests/test_capture.py
	$(PYTHON) firmware/tests/test_lut.py
	$(PYTHON) firmware/tests/test_host_tools.py
	$(PYTHON) firmware/tests/mutate_modules.py

.PHONY: check sanitize analyze cov arm-check arm-build mutants sense wire all
all: check sanitize analyze cov mutants

$(DIR):
	mkdir -p $@
sense:
	$(PYTHON) hardware/scripts/sense.py

$(DIR)/check: $(SRC) $(TEST) $(HDR) | $(DIR)
	$(CC) -O2 $(FLAGS) $(SRC) $(TEST) -o $@
$(DIR)/self: $(SRC) $(SELF) $(HDR) | $(DIR)
	$(CC) -Os -DRM_TEST_HOST $(FLAGS) $(SRC) $(SELF) -o $@
$(DIR)/librm.so: firmware/src/rm_frame.c $(HDR) | $(DIR)
	$(CC) -O2 $(FLAGS) -fPIC -shared $< -o $@
wire: $(DIR)/librm.so
	$(PYTHON) firmware/tests/test_wire.py
check: sense $(DIR)/check $(DIR)/self wire
	$(DIR)/check
	$(DIR)/self
sanitize: | $(DIR)
	$(CC) -O1 $(FLAGS) -g -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie $(SRC) $(TEST) -o $(DIR)/san
	$(DIR)/san
	$(CC) -std=c11 -O1 -Wall -Wextra -Werror -I firmware/modules -I firmware/include -g -fsanitize=address,undefined,float-cast-overflow -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie firmware/tests/module_boundaries.c -lm -o $(DIR)/bounds_san
	$(DIR)/bounds_san
	$(CC) -std=c11 -O1 -Wall -Wextra -Werror -I firmware/modules -I firmware/include -g -fsanitize=address,undefined,float-cast-overflow -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie firmware/tests/test_c10_3_1_modules.c $(SRC) -lm -o $(DIR)/modules_san
	$(DIR)/modules_san
analyze: | $(DIR)
	$(CC) -O0 $(FLAGS) -fanalyzer -c firmware/src/rm_frame.c -o $(DIR)/frame.o
	$(CC) -O0 $(FLAGS) -fanalyzer -c firmware/src/rm_safe.c -o $(DIR)/safe.o
	$(CC) -O0 $(FLAGS) -fanalyzer -c firmware/src/rm_bridge.c -o $(DIR)/bridge.o
cov: | $(DIR)
	@set -e; here=$$(mktemp -d $(DIR)/cov.XXXXXX); \
	  $(CC) -O0 $(FLAGS) --coverage -fprofile-abs-path $(SRC) $(TEST) -o $$here/testcov; \
	  $$here/testcov >/dev/null; \
	  cd $$here && gcov -b testcov-rm_safe.gcno testcov-rm_frame.gcno testcov-rm_bridge.gcno
mutants:
	$(PYTHON) firmware/tests/mutations.py
arm-check:
	$(PYTHON) firmware/tests/arm_frontend.py
arm-build:
	sh firmware/target/arm.sh
