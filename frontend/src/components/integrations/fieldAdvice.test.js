import {expect,it} from 'vitest'
import {recommend,issueFor} from './fieldAdvice'
const item={to:'body.sku',type:'string'}
const source={path:'order.sku',type:'string',value:'0018'}
it('唯一编码保留前导零，来源重名不猜',()=>{
 expect(recommend(item,[source]).pick.value).toBe('0018')
 expect(recommend(item,[source,{...source,path:'product.sku'}]).pick).toBeUndefined()
})
it('不会把分当成元，把未税当成含税或把高密级降到普通字段',()=>{
 const a={...item,label:'含税',unit:'元'}
 for(const b of [{...source,unit:'分'},{...source,unit:'元',alias:'未税'},
                  {...source,unit:'元',level:3},{...source,unit:'元',type:'integer'}]){
   expect(recommend(a,[b]).pick).toBeUndefined()
 }
 expect(recommend({...item,to:'body.price'},[{...source,path:'a.price'}]).pick).toBeUndefined()
 expect(issueFor({...a,from:source.path},[{...source,unit:'分'}])).toContain('单位不同')
})
it('换算必须给出倍数，缺省系数不猜',()=>{
 const rule={...item,op:'scale',from:source.path}
 expect(issueFor(rule,[source])).toContain('换算倍数')
 expect(issueFor({...rule,factor:'0.01'},[source])).toBe('')
})

it('已审批对照优先于业务编码，重复编码和名称冲突均需核对',()=>{
 const a={...source,code:'0018',alias:'物料'}
 const b={...source,path:'product.sku',code:'0018',alias:'物料'}
 const r={...item,code:'0018'}
 expect(recommend(r,[a,b]).pick).toBeUndefined()
 expect(recommend(r,[a,b],[{approved:true,to:r.to,from:b.path}]).pick).toBe(b)
 expect(recommend({...r,label:'其他'},[a]).pick).toBeUndefined()
 expect(recommend(r,[a,b],[{approved:true,to:r.to,from:a.path},{approved:true,to:r.to,from:b.path}]).pick).toBeUndefined()
})
