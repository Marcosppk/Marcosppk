# TeclaDance

Engenharia reversa de um teclado USB.

## Passo a passo

```
pip install hidapi
python hid_recon.py list
```

1. **Identificar** — anote o `VID:PID` do teclado e as interfaces dele.
   Interfaces com page `0xff00` ou maior (marcadas `VENDOR`) costumam ser o
   canal de configuração (LEDs, macros, firmware) e são as mais interessantes.
2. **Descriptor** — `python hid_recon.py desc VID:PID -i N --save desc.bin`
   mostra o formato de cada report (tamanho, IDs, quais bits são teclas).
3. **Captura** — `python hid_recon.py sniff VID:PID -i N -o captura.csv` e
   aperte uma tecla por vez. A segunda linha de cada report mostra só os bytes
   que mudaram, então dá para mapear tecla → byte/bit.
4. **Feature reports** — `python hid_recon.py feature VID:PID -i N` testa
   quais IDs respondem.
5. **Software do fabricante** — para descobrir os comandos de configuração,
   capture o tráfego USB com Wireshark + USBPcap (Windows) ou `usbmon` (Linux)
   enquanto usa o software oficial.

## Permissões por sistema

| Sistema | Observação |
|---|---|
| Linux   | `sudo` ou regra udev para `/dev/hidraw*`; `lsusb -v -d VID:PID` dá os descriptors USB |
| macOS   | Terminal precisa de permissão de "Monitoramento de Entrada" |
| Windows | o sistema bloqueia a leitura da interface de teclado; use as interfaces vendor ou USBPcap |
