.PHONY: init dist publish clean

init:
	pip install --upgrade build twine

dist: clean
	python -m build

publish: dist
	twine upload dist/*

clean:
	rm -fr build dist *.egg-info
