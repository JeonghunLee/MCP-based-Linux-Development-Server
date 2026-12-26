# Steps of the pipeline "Board-Linux", from top to bottom. Its settings are in Board-Linux.toml.
# After a failure it measures the current, so that a missing supply is found at once.

on_failure() {
    step supply --power measure
}

step boot --power cycle --expect "login:" --timeout 60
step login --send $'root\n' --expect "# "
step memory --uart "cat /proc/meminfo" --min MemAvailable=100000
step network --pause 5 --ssh "uptime"
step errors --ssh "sh -c 'dmesg --level=emerg,alert,crit,err | wc -l'" --max number=0
