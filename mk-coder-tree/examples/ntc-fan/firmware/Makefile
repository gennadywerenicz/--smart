CC ?= cc
CFLAGS ?= -std=c99 -Wall -Wextra -Werror

test: build/test_app
	./build/test_app

build/test_app: App/app.c Tests/test_app.c App/app.h Config/app_config.h
	mkdir -p build
	$(CC) $(CFLAGS) -IApp -IConfig App/app.c Tests/test_app.c -o $@

clean:
	rm -rf build
