CROSS ?= arm-none-eabi-

.PHONY: all clean
all: hello.elf crash.elf

%.elf: %.o
	$(CROSS)ld -Ttext=0 -e reset -o $@ $<

hello.o: hello.s
	$(CROSS)as -o $@ $<

crash.o: hello.s
	$(CROSS)as --defsym CRASH=1 -o $@ $<

clean:
	rm -f hello.o hello.elf crash.o crash.elf
