# Criterios de clasificación de retrasos (material ilustrativo)

> Documento de apoyo para un proyecto académico. No es un protocolo oficial de Adif ni de Renfe. Los umbrales coinciden con la configuración de la herramienta (`SEVERE_DELAY_MIN`, `CRITICAL_DELAY_MIN`).

## Retraso leve

Retraso de menos de 15 minutos en la próxima parada. No requiere notificación. Se registra en el histórico para el cálculo de puntualidad.

## Retraso severo

Retraso igual o superior a 15 minutos y menor de 30. El tren se marca en el panel de estado con alerta amarilla. Hay que comprobar si otros servicios del mismo corredor presentan retrasos similares, y si es así, tratarlo como posible propagación.

## Retraso crítico

Retraso igual o superior a 30 minutos. El tren se marca en rojo y debe notificarse de inmediato al responsable de circulación del tramo. Se registra la hora de la incidencia y su evolución en el parte correspondiente.

## Cálculo del porcentaje de la red afectada

El porcentaje de trenes con retraso severo se calcula sobre el total de trenes de larga distancia en circulación en el momento de la consulta. Un porcentaje alto aislado puede deberse a un solo corredor; conviene desglosarlo por línea antes de concluir que existe un problema general.
