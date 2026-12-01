"""Atualização do corpus por agenda e por gatilho interno (#76).

Fonte oficial não manda aviso de mudança, então a coleta roda por agenda (uma frequência por fonte) e
um webhook autenticado reprocessa uma fonte sob demanda.

- `registro`: histórico de execuções e falhas (uma linha JSON por execução).
- `trava`: uma execução por fonte de cada vez, entre threads e entre processos.
- `versoes`: guarda a versão anterior de cada fonte para voltar atrás.
- `orquestrador`: coleta → reindexa só a fonte → registra.
- `agendador`: frequência de cada fonte, o que está devido e o APScheduler.
"""
