"""Session 只记录最近访问的存档，业务查询仍由路由限定。"""

from ops.models import Save

CURRENT_SAVE = "current_save_id"


def remember_save(request, save):
    if request.method == "GET" and request.session.get(CURRENT_SAVE) != save.pk:
        request.session[CURRENT_SAVE] = save.pk


def current_save(request):
    pk = request.session.get(CURRENT_SAVE)
    if pk is None:
        return None
    save = Save.objects.filter(pk=pk).first()
    if save is None:
        request.session.pop(CURRENT_SAVE, None)
    return save
