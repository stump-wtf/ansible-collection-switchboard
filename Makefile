# tvdinner.switchboard
#
# Manage a Switchboard deployment (https://switchboard.stump.wtf/) from Ansible:
# vend agent endpoints, keep a webhook's routing rules and routes as declared,
# push todos, and pause or resume queues.
#
# Uniform entry point (repo convention): CI runs exactly these targets.
# The repo is symlinked into a collection tree so plugins import under the
# ansible_collections.tvdinner.switchboard namespace.

PYTHON ?= python3

.PHONY: test lint check clean build-tree

build-tree:
	@mkdir -p build/ansible_collections/tvdinner
	@ln -sfn ../../.. build/ansible_collections/tvdinner/switchboard

test: build-tree
	PYTHONPATH=build $(PYTHON) -m pytest tests/ -v

lint: build-tree
	$(PYTHON) -m compileall -q plugins tests
	yamllint .
	$(PYTHON) -m flake8 plugins tests --max-line-length=120 --extend-ignore=E402

check: lint test

clean:
	rm -rf build
