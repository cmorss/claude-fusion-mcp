# READ-ONLY read-back of the active Fusion document, so Claude can see what a human changed in the UI.
# Prints one line  JSON:{...}  with: user parameters, model (sketch-dimension) parameters, the timeline
# (index, name, type, suppressed, health), bodies and volumes, components, open documents, the active command.
import json
import adsk.core, adsk.fusion

def run(context):
    app = adsk.core.Application.get()
    out = {'doc': None, 'saved': None, 'documents': [], 'user_params': {}, 'model_params': {}, 'timeline': [], 'bodies': {}, 'components': [], 'marker': None}
    for i in range(app.documents.count):
        d = app.documents.item(i)
        out['documents'].append({'name': d.name, 'saved': d.isSaved, 'active': d == app.activeDocument, 'product': 'design' if d.products.count and d.products.itemByProductType('DesignProductType') else ''})
    try:
        out['active_command'] = app.userInterface.activeCommand
    except Exception as e:
        out['active_command'] = 'n/a: ' + str(e)[:40]
    des = adsk.fusion.Design.cast(app.activeProduct)
    if des is not None:
        out['doc'] = app.activeDocument.name
        out['saved'] = app.activeDocument.isSaved
        out['user_params'] = {p.name: p.expression for p in des.userParameters}
        for p in des.allParameters:
            if p.name in out['user_params']:
                continue
            try:
                out['model_params'][p.name] = [p.expression, round(p.value, 5), p.role]
            except Exception:
                pass
        tl = des.timeline
        for i in range(tl.count):
            it = tl.item(i)
            ent = it.entity
            out['timeline'].append([i, it.name, ent.objectType.split('::')[-1] if ent else 'group', bool(it.isSuppressed), int(it.healthState)])
        out['marker'] = tl.markerPosition
        out['bodies'] = {o.name + '/' + b.name: round(b.physicalProperties.volume, 3) for o in des.rootComponent.occurrences for b in o.component.bRepBodies}
        for b in des.rootComponent.bRepBodies:
            out['bodies']['(root)/' + b.name] = round(b.physicalProperties.volume, 3)
        out['components'] = [c.name for c in des.allComponents]
    print('JSON:' + json.dumps(out))
