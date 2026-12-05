.PHONY: data baseline train evaluate desktop desktop-exe test
data:
	python -m src.data.download
	python -m src.data.clean
baseline:
	python -m src.data.baseline
train:
	python -m src.models.train
evaluate:
	python -m src.models.evaluate
desktop:
	python -m src.desktop
desktop-exe:
	python -m src.desktop.build
test:
	python -m pytest -q
