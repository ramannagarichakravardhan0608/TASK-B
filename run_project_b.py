#!/usr/bin/env python3
from project_b.cli import main
import runpy
main()
runpy.run_path('write_docs.py')
