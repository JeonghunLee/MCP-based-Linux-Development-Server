/* A Digilent device for the tests, without hardware. Channel 1 has 3.3 V, channel 2 a square wave of 1 kHz.
   It has only functions that measure, so the tests fail if the code tries to drive an output.
   FAKE_DWF is a folder: the file "calls" logs openings and closings; the files "absent", "used", and "broken" change
   what the device does. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static double rate = 1e6, range = 5, level = 0;
static int samples = 8192, trigger = 0, trigger_channel = 0;

static char *path(const char *name) {
    static char text[4096];
    snprintf(text, sizeof text, "%s/%s", getenv("FAKE_DWF"), name);
    return text;
}
static int is(const char *name) { return access(path(name), F_OK) == 0; }
static void note(const char *text) {
    FILE *file = fopen(path("calls"), "a");
    fprintf(file, "%s\n", text);
    fclose(file);
}
static double limit(double value) { return fmax(-range / 2, fmin(range / 2, value)); }

int FDwfGetLastErrorMsg(char *text) { strcpy(text, "device lost\n"); return 1; }
int FDwfEnum(int filter, int *count) { *count = is("absent") ? 0 : is("two") ? 2 : 1; return 1; }
int FDwfEnumSN(int index, char *text) { sprintf(text, "SN:TEST%d", index); return 1; }
int FDwfEnumDeviceIsOpened(int index, int *used) { *used = is("used"); return 1; }
int FDwfDeviceOpen(int index, int *handle) { *handle = 7 + index; note(index ? "open 1" : "open 0"); return 1; }
int FDwfDeviceClose(int handle) { note("close"); return 1; }
int FDwfAnalogInChannelCount(int handle, int *count) { *count = 2; return 1; }
int FDwfAnalogInBufferSizeInfo(int handle, int *low, int *high) { *low = 16; *high = 8192; return 1; }
int FDwfAnalogInFrequencyInfo(int handle, double *low, double *high) { *low = 0.02; *high = 1e8; return 1; }
int FDwfAnalogInChannelEnableSet(int handle, int channel, int on) { return 1; }
int FDwfAnalogInChannelOffsetSet(int handle, int channel, double volt) { return volt == 0; }
int FDwfAnalogInChannelRangeSet(int handle, int channel, double volt) { range = volt; return 1; }
int FDwfAnalogInAcquisitionModeSet(int handle, int mode) { return mode == 0; }
int FDwfAnalogInFrequencySet(int handle, double value) { rate = value; return 1; }
int FDwfAnalogInFrequencyGet(int handle, double *value) { *value = rate; return 1; }
int FDwfAnalogInBufferSizeSet(int handle, int count) { samples = count; return 1; }
int FDwfAnalogInTriggerSourceSet(int handle, unsigned char source) { trigger = source; return 1; }
int FDwfAnalogInTriggerAutoTimeoutSet(int handle, double seconds) { return seconds == 0; }
int FDwfAnalogInTriggerTypeSet(int handle, int type) { return type == 0; }
int FDwfAnalogInTriggerChannelSet(int handle, int channel) { trigger_channel = channel; return 1; }
int FDwfAnalogInTriggerLevelSet(int handle, double volt) { level = volt; return 1; }
int FDwfAnalogInTriggerConditionSet(int handle, int slope) { return slope == 0 || slope == 1; }
int FDwfAnalogInTriggerPositionSet(int handle, double seconds) { return 1; }
int FDwfAnalogInConfigure(int handle, int configure, int start) { return !is("broken"); }
int FDwfAnalogInStatus(int handle, int read, unsigned char *state) {
    int edge = trigger_channel == 1 && level > 0 && level < 3;
    *state = trigger == 0 || edge ? 2 : 1;
    return 1;
}
int FDwfAnalogInStatusData(int handle, int channel, double *values, int count) {
    if (count != samples) return 0;
    for (int i = 0; i < count; i++)
        values[i] = limit(channel == 0 ? 3.3 : fmod(i / rate, 1e-3) < 0.5e-3 ? 3 : 0);
    return 1;
}
