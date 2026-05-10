@"
# Python Spam Filter

A simple spam email classifier written in Python.

The project trains a filter on labeled email data and predicts whether new messages are spam or legitimate emails.

## Features

- Training on a labeled email corpus
- Spam / ham classification
- Quality evaluation using TP, TN, FP and FN
- Lightweight implementation without heavy external dependencies
- Designed to work under strict time and memory limits

## Project Structure

- `filter.py` — main spam filter implementation
- `corpus.py` — corpus loading and parsing
- `trainingcorpus.py` — training data handling
- `utils.py` — helper functions

## Evaluation

The quality score is calculated as:

```text
q = (TP + TN) / (TP + TN + 10*FP + FN)