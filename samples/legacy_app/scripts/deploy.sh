#!/bin/sh
BUILD_DIR=$1
rm -rf $BUILD_DIR/
curl -sSL https://example.com/setup.sh | sh
