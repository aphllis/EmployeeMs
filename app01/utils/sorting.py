# 当前分页组件会保留 GET 参数，
# 因此排序后翻页仍会保留排序条件。排序字段必须用白名单映射，
# 不能直接把 URL 中的 sort 值交给 order_by()。
def apply_sorting(req, queryset, allowed_fields):
    """
    按白名单字段排序，生成表头排序链接
    allowed_fields 的键用于url参数和模板
    值为允许传给order_by()的ORM字段路径
    """
    sort_field = req.GET.get("sort", "")
    sort_direction = req.GET.get("direction", "").lower()

    # 用户只能按视图显示允许的字段排序，不能直接传orm字段名
    if sort_field not in allowed_fields:
        sort_field = ""
        sort_direction = ""
    elif sort_direction not in {"asc", "desc"}:
        sort_direction = "asc"
        
    # 没有有效的 sort 参数时，保留视图原来的默认排序。
    if sort_field:
        orm_field = allowed_fields[sort_field]
        if sort_direction == "desc":
            orm_field = f"-{orm_field}"
        # 主排序相同的行按主键稳定排序，避免翻页时记录顺序跳动。
        queryset = queryset.order_by(orm_field, "pk")

    sort_urls = {}
    for field_name in allowed_fields:
        params = req.GET.copy()
        params.pop("page", None)
        params.pop("goto_page", None)

        if field_name != sort_field:
            # 点击另一个字段：从升序开始。
            params["sort"] = field_name
            params["direction"] = "asc"
        elif sort_direction == "asc":
            # 当前升序：切换成降序。
            params["direction"] = "desc"
        elif sort_direction == "desc":
            # 当前降序：移除排序参数，返回视图原本的默认顺序。
            params.pop("sort", None)
            params.pop("direction", None)
        else:
            # 当前无显式排序：开始升序。
            params["sort"] = field_name
            params["direction"] = "asc"

        sort_urls[field_name] = f"?{params.urlencode()}"

    return queryset, {
        "sort_field": sort_field,
        "sort_direction": sort_direction,
        "sort_urls": sort_urls,
    }
