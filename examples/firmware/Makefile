CROSS ?= arm-none-eabi-

hello.elf: hello.o
	$(CROSS)ld -Ttext=0 -e reset -o $@ $<

hello.o: hello.s
	$(CROSS)as -o $@ $<

.PHONY: clean
clean:
	rm -f hello.o hello.elf
