#!/bin/bash

name=$1
hostname=$2
folder=$3

[ ! -d "/mnt/$name" ] && mkdir "/mnt/$name"
echo mountpoint -q "/mnt/$name"
echo mount -t cifs //$hostname/$folder "/mnt/$name" -o credentials=/mnt/credentials
mountpoint -q "/mnt/$name" || mount -t cifs //$hostname/$folder "/mnt/$name" -o credentials=/mnt/credentials
