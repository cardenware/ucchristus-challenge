src/
├── challenge.py                 # composición de dependencias y CLI
├── application/
│   └── ports.py                 # puertos hexagonales
├── config/
│   └── settings.py
│
├── core/
│   ├── entities.py              # entidades del dominio
│   ├── classifier.py            # reglas de clasificación
│   └── preprocessing.py
│
├── infrastructure/
│   ├── loaders.py               # adaptador CSV
│   ├── ollama.py                # adaptador Ollama
│   └── sqlite_vec.py            # adaptador SQLite/sqlite-vec
│
└── utils/
    ├── anonymizer.py
    └── folders.py

egm-doc/
└── README.md                    # documentación aislada del proceso EGM
    