"""Implementation strategies, physical generation and coupled replay.

``strategy`` generates model-independent physical inventories. The explicitly
named ``coupled_*`` modules support annual scientific feedback and exact replay.
Shared selection, design and cost helpers keep these workflows consistent.
Import concrete modules as needed; package import does not load native science.
"""
