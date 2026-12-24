CROSS ?= arm-none-eabi-

.PHONY: all clean
all: hello.elf crash.elf

%.elf: %.o
	$(CROSS)ld -Ttext=0 -e reset -o $@ $<

hello.o: hello.s
	$(CROSS)as -g -o $@ $<

crash.o: hello.s
	$(CROSS)as -g --defsym CRASH=1 -o $@ $<

clean:
	rm -f hello.o hello.elf crash.o crash.elf
